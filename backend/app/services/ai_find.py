"""AI 自然语言找位服务（阶段七 7-D）。

职责：
1. 接收学生自然语言需求；
2. 调用真实模型（openai 兼容协议）解析为结构化条件；
3. 无真实凭据时降级为规则解析（明确标记 degraded，不冒充真实模型）；
4. Pydantic 校验字段范围；
5. 将合法条件交给现有 availability service 做真实空档查询；
6. 返回候选（含推荐理由，仅引用后端真实场地属性）。

安全边界：
- 密钥仅从环境变量读取；
- AI 只负责解析，不决定场地是否空闲；空闲状态一律来自 availability；
- 不生成虚假候选，不伪造调用。
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, time, timedelta

from app.core.config import settings
from app.core.time_utils import now_shanghai
from app.core.venue_catalog import CATEGORY_LABELS, category_label, equipment_label
from app.schemas.ai_find import (
    AiCandidate,
    AiFindData,
    AiParsedCondition,
)
from app.services import availability

logger = logging.getLogger("app.ai_find")

# 中文关键词 -> 分类映射（降级规则解析用，仅兜底，不替代模型）。
_KEYWORD_CATEGORY = [
    ("自习", "STUDY_ROOM"),
    ("研讨", "GROUP_ROOM"),
    ("讨论", "GROUP_ROOM"),
    ("小组", "GROUP_ROOM"),
    ("活动", "ACTIVITY_ROOM"),
    ("讲座", "ACTIVITY_ROOM"),
    ("教室", "CLASSROOM"),
    ("上课", "CLASSROOM"),
]

# 中文关键词 -> 设备映射（降级规则解析用）。
_KEYWORD_EQUIPMENT = [
    ("投影", "PROJECTOR"),
    ("白板", "WHITEBOARD"),
    ("空调", "AIR_CONDITIONER"),
    ("wifi", "WIFI"),
    ("无线", "WIFI"),
    ("插座", "POWER_OUTLET"),
    ("电脑", "COMPUTER"),
    ("电源", "POWER_OUTLET"),
]


class AiServiceUnavailable(Exception):
    """AI 服务不可用（无凭据 / 超时 / 网络错误）。"""


# --------------------------------------------------------------------------
# 模型调用（openai 兼容）
# --------------------------------------------------------------------------

_SYSTEM_PROMPT_TEMPLATE = (
    "你是校园场地预约平台的智能找位助手。请从用户的中文需求中提取预约条件，"
    "只输出一个 JSON 对象，不要输出任何其他文字，不要用 markdown 代码块包裹。字段如下：\n"
    '{{"date":"YYYY-MM-DD 或 null","start_time":"HH:MM 或 null","end_time":"HH:MM 或 null",'
    '"participant_count":整数或 null,"category":"分类枚举或 null",'
    '"equipment":["设备枚举"] 或 [],"preferences":"偏好描述或 null"}}\n'
    "规则：\n"
    "1. 今天是 {today}，相对日期（明天/后天/今天）必须换算为今天的实际日期。\n"
    '2. category 只能是这些枚举之一：STUDY_ROOM（自习）、GROUP_ROOM（研讨/讨论）、'
    'ACTIVITY_ROOM（活动）、CLASSROOM（教室）、OTHER；不能输出中文。\n'
    '3. equipment 只能是这些枚举之一：PROJECTOR（投影）、WHITEBOARD（白板）、'
    'AIR_CONDITIONER（空调）、WIFI（无线网络）、POWER_OUTLET（插座）、COMPUTER（电脑）；'
    '不能输出中文。\n'
    '4. 用户没说具体时刻时，start_time/end_time 返回 null，不要臆造时间；'
    '用户说"下午"但没给具体时刻，时间返回 null。\n'
    '5. preferences 无法归类时返回 null。\n'
)


def _call_model(query: str) -> AiParsedCondition:
    """调用真实模型解析自然语言，返回结构化条件。

    无凭据 / 超时 / 无效 JSON / 网络错误时抛出 AiServiceUnavailable，
    由上层降级。
    """
    if not settings.ai_api_key or not settings.ai_base_url or not settings.ai_model:
        raise AiServiceUnavailable("AI 服务未配置（缺少 AI_API_KEY / AI_BASE_URL / AI_MODEL）")

    try:
        from openai import OpenAI  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise AiServiceUnavailable("缺少 openai SDK 依赖") from exc

    client = OpenAI(
        api_key=settings.ai_api_key,
        base_url=settings.ai_base_url,
        timeout=settings.ai_timeout_seconds,
    )
    today = now_shanghai().date().isoformat()
    prompt = _SYSTEM_PROMPT_TEMPLATE.format(today=today)

    try:
        resp = client.chat.completions.create(
            model=settings.ai_model,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": query},
            ],
            temperature=0,
        )
    except Exception as exc:  # noqa: BLE001 - 超时/限流/网络统一降级
        raise AiServiceUnavailable(f"模型调用失败：{type(exc).__name__}") from exc

    raw = resp.choices[0].message.content or ""
    # 去掉可能的 markdown 代码块包裹。
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AiServiceUnavailable("模型返回无效 JSON") from exc

    # 模型可能返回中文枚举，做一次归一化映射兜底。
    category = _normalize_category(parsed.get("category"))
    equipment = _normalize_equipment(parsed.get("equipment"))
    preferences = parsed.get("preferences")
    if preferences == [] or preferences == "":
        preferences = None

    condition = AiParsedCondition(
        date=parsed.get("date"),
        start_time=parsed.get("start_time"),
        end_time=parsed.get("end_time"),
        participant_count=parsed.get("participant_count"),
        category=category,
        equipment=equipment,
        preferences=preferences,
    )
    return condition


_CATEGORY_ALIASES = {
    "自习": "STUDY_ROOM",
    "自习空间": "STUDY_ROOM",
    "研讨": "GROUP_ROOM",
    "讨论": "GROUP_ROOM",
    "讨论空间": "GROUP_ROOM",
    "小组": "GROUP_ROOM",
    "活动": "ACTIVITY_ROOM",
    "讲座": "ACTIVITY_ROOM",
    "教室": "CLASSROOM",
    "上课": "CLASSROOM",
}

_EQUIPMENT_ALIASES = {
    "投影": "PROJECTOR",
    "投影仪": "PROJECTOR",
    "白板": "WHITEBOARD",
    "空调": "AIR_CONDITIONER",
    "wifi": "WIFI",
    "无线": "WIFI",
    "插座": "POWER_OUTLET",
    "电脑": "COMPUTER",
}


def _normalize_category(value) -> str | None:
    if not value:
        return None
    if value in ("STUDY_ROOM", "GROUP_ROOM", "ACTIVITY_ROOM", "CLASSROOM", "OTHER"):
        return value
    for alias, code in _CATEGORY_ALIASES.items():
        if alias in str(value):
            return code
    return None


def _normalize_equipment(value) -> list[str]:
    result: list[str] = []
    if not value:
        return result
    if isinstance(value, str):
        value = [value]
    for item in value:
        item = str(item)
        if item in ("PROJECTOR", "WHITEBOARD", "AIR_CONDITIONER", "WIFI", "POWER_OUTLET", "COMPUTER"):
            if item not in result:
                result.append(item)
            continue
        for alias, code in _EQUIPMENT_ALIASES.items():
            if alias in item and code not in result:
                result.append(code)
                break
    return result


# --------------------------------------------------------------------------
# 降级规则解析（无模型凭据时兜底）
# --------------------------------------------------------------------------

_NUM_RE = re.compile(r"(\d+)\s*(?:人|个)")
_DATE_ABS_RE = re.compile(r"(?:(\d{4})[年/-])?(\d{1,2})[月/-](\d{1,2})")
_TIME_RE = re.compile(r"(?:(\d{1,2})[:：](\d{2}))")
_TIME_POINT_RE = re.compile(r"(下午|上午|中午|晚上|傍晚)?\s*(\d{1,2})(?:点|时)(?:(\d{1,2})分|半)?")
# 中文数字 -> 阿拉伯数字（时间表述用）。
_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12}
# 「X点到Y点」区间（如「两点到四点」「2点到4点」）。
_TIME_RANGE_RE = re.compile(
    r"(下午|上午|中午|晚上|傍晚)?\s*([零一二两三四五六七八九十\d]{1,3})(?:点|时)"
    r"\s*(?:到|至|—|-|~)\s*"
    r"(下午|上午|中午|晚上|傍晚)?\s*([零一二两三四五六七八九十\d]{1,3})(?:点|时)"
)


def _cn_to_int(text: str) -> int | None:
    """中文数字转整数（支持 一~十二 及阿拉伯数字）。"""
    text = text.strip()
    if text.isdigit():
        return int(text)
    return _CN_NUM.get(text)


def _resolve_hour(period: str | None, hour: int) -> int:
    """根据时段（下午/晚上/中午）将 12 小时制换算为 24 小时制。"""
    if period in ("下午", "晚上", "傍晚") and hour < 12:
        return hour + 12
    if period == "中午" and hour < 12:
        return hour + 12
    if period == "上午" and hour == 12:
        return 0
    return hour


def _parse_relative_date(text: str) -> str | None:
    """解析相对日期（今天/明天/后天），返回 YYYY-MM-DD（北京时间）。"""
    today = now_shanghai().date()
    if "后天" in text:
        return (today + timedelta(days=2)).isoformat()
    if "明天" in text or "明日" in text:
        return (today + timedelta(days=1)).isoformat()
    if "今天" in text or "今日" in text:
        return today.isoformat()
    m = _DATE_ABS_RE.search(text)
    if m:
        year = int(m.group(1)) if m.group(1) else today.year
        month = int(m.group(2))
        day = int(m.group(3))
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    return None


def _parse_time(text: str, *, prefer_start: bool) -> str | None:
    """解析开始/结束时间 HH:MM；无法确定时返回 None（不臆造）。"""
    # 优先显式 HH:MM。
    for m in _TIME_RE.finditer(text):
        hh = int(m.group(1))
        mm = int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    # 中文「X点/时」。
    m = _TIME_POINT_RE.search(text)
    if m:
        hh = int(m.group(2))
        mm = int(m.group(3)) if m.group(3) else 0
        period = m.group(1)
        if period in ("下午", "晚上", "傍晚") and hh < 12:
            hh += 12
        if period == "中午" and hh < 12:
            hh += 12
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    return None


def _parse_fallback(query: str) -> AiParsedCondition:
    """降级规则解析：只解析明确信息，不臆造时间/人数。"""
    condition = AiParsedCondition()

    condition.date = _parse_relative_date(query)

    # 人数。
    m = _NUM_RE.search(query)
    if m:
        condition.participant_count = int(m.group(1))

    # 分类。
    for kw, code in _KEYWORD_CATEGORY:
        if kw in query:
            condition.category = code
            break

    # 设备。
    for kw, code in _KEYWORD_EQUIPMENT:
        if kw in query and code not in condition.equipment:
            condition.equipment.append(code)

    # 时间：优先「X点到Y点」区间表述。
    rng = _TIME_RANGE_RE.search(query)
    if rng:
        start_hour = _cn_to_int(rng.group(2))
        end_hour = _cn_to_int(rng.group(4))
        start_period = rng.group(1)
        end_period = rng.group(3)
        # 结束时段缺失时，沿用开始时段（「下午两点到四点」四点也属下午）。
        if end_period is None:
            end_period = start_period
        if start_hour is not None and end_hour is not None:
            s = _resolve_hour(start_period, start_hour)
            e = _resolve_hour(end_period, end_hour)
            if 0 <= s <= 23 and 0 <= e <= 23 and s < e:
                condition.start_time = f"{s:02d}:00"
                condition.end_time = f"{e:02d}:00"
                return condition

    # 显式 HH:MM（两个时间点则作为 start/end）。
    times = _TIME_RE.findall(query)
    if len(times) >= 2:
        condition.start_time = f"{int(times[0][0]):02d}:{int(times[0][1]):02d}"
        condition.end_time = f"{int(times[1][0]):02d}:{int(times[1][1]):02d}"
    elif len(times) == 1:
        condition.start_time = f"{int(times[0][0]):02d}:{int(times[0][1]):02d}"
    elif _TIME_POINT_RE.search(query):
        condition.start_time = _parse_time(query, prefer_start=True)

    return condition


# --------------------------------------------------------------------------
# 缺失字段判定
# --------------------------------------------------------------------------

def _missing_fields(condition: AiParsedCondition) -> list[str]:
    """识别缺失的必填/关键字段，返回提示列表。"""
    missing = []
    if not condition.date:
        missing.append("日期")
    if not condition.start_time:
        missing.append("开始时间")
    if not condition.end_time:
        missing.append("结束时间")
    if condition.participant_count is None:
        missing.append("人数")
    return missing


# --------------------------------------------------------------------------
# 主入口
# --------------------------------------------------------------------------

def find_venues_by_ai(db, query: str) -> AiFindData:
    """AI 找位主流程。

    优先真实模型解析；失败或无凭据则降级规则解析。
    解析结果经 Pydantic 校验后，交给 availability 做真实空档查询。
    """
    degraded = False
    degrade_reason = None
    parsed: AiParsedCondition | None = None

    try:
        parsed = _call_model(query)
    except AiServiceUnavailable as exc:
        degraded = True
        degrade_reason = str(exc)
        logger.info("ai_find degraded: %s", degrade_reason)
    except Exception as exc:  # noqa: BLE001 - 任何模型异常都不阻断，走降级
        degraded = True
        degrade_reason = f"模型解析异常：{type(exc).__name__}"
        logger.exception("ai_find model error")

    if parsed is None:
        parsed = _parse_fallback(query)

    missing = _missing_fields(parsed)

    # 字段不全：返回解析结果 + 缺失提示，不查空档。
    if missing:
        return AiFindData(
            parsed=parsed,
            candidates=[],
            degraded=degraded,
            degrade_reason=degrade_reason,
            missing_hint="请补充：" + "、".join(missing),
        )

    # 字段齐全：真实空档查询。
    candidates = _query_candidates(db, parsed)
    return AiFindData(
        parsed=parsed,
        candidates=candidates,
        degraded=degraded,
        degrade_reason=degrade_reason,
    )


def _query_candidates(db, condition: AiParsedCondition) -> list[AiCandidate]:
    """将合法条件交给 availability 查询真实空档，转为候选。

    注意：availability 的 equipment 参数语义是「特殊审批设备条件」（special_rules），
    而非「场地已配备设备」。AI 找位要筛的是「已配备设备」，因此这里只传
    capacity_min 给 availability，拿到空档后按 venue.equipment 自行筛选设备与分类。
    """
    target = date.fromisoformat(condition.date)
    now = now_shanghai()
    data = availability.query_available_venues(
        db,
        target=target,
        now=now,
        capacity_min=condition.participant_count,
        equipment=[],  # 不传特殊审批设备，避免语义混淆
        page=1,
        page_size=50,
    )

    # 按 venue_id 批量补查 category / equipment（已配备设备）。
    category_map: dict[int, str | None] = {}
    building_map: dict[int, str | None] = {}
    equipment_map: dict[int, list[str]] = {}
    if data.items:
        from app.models.venue import Venue

        venue_ids = [it.venue_id for it in data.items]
        for v in db.query(Venue).filter(Venue.id.in_(venue_ids)).all():
            category_map[v.id] = v.category
            building_map[v.id] = v.building
            equipment_map[v.id] = list(v.equipment or [])

    candidates: list[AiCandidate] = []
    start_minutes = _to_minutes(condition.start_time)
    end_minutes = _to_minutes(condition.end_time)

    for item in data.items:
        # 分类过滤（AI 解析出的分类）。
        if condition.category and category_map.get(item.venue_id) != condition.category:
            continue

        # 设备过滤（AI 需要的「已配备设备」，场地须全部具备）。
        venue_equip = equipment_map.get(item.venue_id, [])
        if condition.equipment and not all(e in venue_equip for e in condition.equipment):
            continue

        # 在场地空档中找覆盖目标时段的连续区间。
        matched = False
        for slot in item.slots:
            s_min = _to_minutes(slot.start_at[11:16])
            e_min = _to_minutes(slot.end_at[11:16])
            if s_min <= start_minutes and end_minutes <= e_min:
                matched = True
                break

        if not matched:
            continue

        capacity_text = f"{item.capacity} 人" if item.capacity else "容量未标注"
        equip_labels = [equipment_label(c) for c in (condition.equipment or [])]
        reason_parts = [f"该场地最多容纳 {capacity_text}"]
        if equip_labels:
            reason_parts.append(f"配备 {'、'.join(equip_labels)}")
        reason = "，".join(reason_parts) + "。"

        category = category_map.get(item.venue_id)
        candidates.append(
            AiCandidate(
                venue_id=item.venue_id,
                display_name=item.display_name,
                category=category,
                category_label=category_label(category),
                building=building_map.get(item.venue_id),
                location=item.location,
                capacity=item.capacity,
                equipment=condition.equipment,
                equipment_labels=equip_labels,
                date=condition.date,
                start_time=condition.start_time,
                end_time=condition.end_time,
                requires_approval=item.rule_hint.requires_approval_possible,
                recommend_reason=reason,
            )
        )

    return candidates


def _to_minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)
