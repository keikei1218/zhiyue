"""预约创建服务（S4-3）。

职责边界：
- 只负责预约创建的领域校验、规则匹配、锁序与事务提交；
- 不做列表 / 详情 / 取消 / 审批（属 S4-4 及之后阶段）；
- 不扣信用分、不做停权检查（30017 保留未实现）。

事务与并发（Q7）：
- 调用方 ``get_current_user`` 已通过 ``db.get(User, ...)`` 开启事务，
  因此本服务不能假设「第一条 SQL 是锁场地」；
- 统一锁序：**场地行 -> 当前用户行 -> 冲突预约行**；
- 场地配置（开放时间 / 维护 / 特殊规则）与冲突预约一律使用当前读
  （``SELECT ... FOR UPDATE`` + ``populate_existing``），避免 RR 快照读到旧值；
- 管理端修改场地配置的接口同样先锁父级场地行，与本服务构成同一锁协议。

时间口径（Q8）：
- 全部使用 ``core.time_utils`` 的北京时间墙钟，半开区间 ``[start_at, end_at)``。
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.codes import BUSINESS_CODES, Code
from app.core.responses import ApiError
from app.core.special_rules import (
    ACTIVITY_TYPES,
    EQUIPMENT_TYPES,
    RULE_TYPE_ACTIVITY_TYPE,
    RULE_TYPE_EXTERNAL_PARTICIPANTS,
    RULE_TYPE_PARTICIPANTS_THRESHOLD,
    RULE_TYPE_SPECIAL_EQUIPMENT,
)
from app.core.time_utils import format_shanghai, now_shanghai
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    CONFLICT_BOOKING_STATUSES,
    QUOTA_BOOKING_STATUSES,
)
from app.models.user import User
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_special_rule import VenueSpecialRule
from app.schemas.booking import BookingCreateData, BookingCreateRequest
from app.schemas.venue import VENUE_STATUS_ENABLED

logger = logging.getLogger("app.booking")

# ---- 业务参数（与业务规则卡 / 契约一致，改动须同步契约）----
SLOT_MINUTES = 30
MIN_DURATION_MINUTES = 30
MAX_DURATION_MINUTES = 120
MAX_ADVANCE_HOURS = 72
MAX_ACTIVE_BOOKINGS = 2

# 预约编号：``B{start_at:%Y%m%d}{id:06d}``，超过六位不截断（直接全量拼接）。
_BOOKING_NO_PREFIX = "B"
_TEMP_BOOKING_NO_PREFIX = "T"


def _biz(key: str, message: str | None = None) -> ApiError:
    """构造业务错误（HTTP 400 / 3xxxx）。"""
    return ApiError(BUSINESS_CODES[key], message)


def _rule_input_invalid(message: str, *, rule_type: str | None = None) -> ApiError:
    """特殊预约入参 / 规则配置非法（30018），并记录 ERROR 日志（fail-closed）。"""
    logger.error("booking rule input invalid: rule_type=%s detail=%s", rule_type, message)
    return ApiError(BUSINESS_CODES["RULE_INPUT_INVALID"], f"特殊预约入参不合法：{message}")


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """合并重叠或首尾紧邻的分钟区间。"""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


# --------------------------------------------------------------------------
# 1. 与场地无关的时间合法性（先做，避免无谓加锁）
# --------------------------------------------------------------------------
def _validate_time_window(start_at: datetime, end_at: datetime, now: datetime) -> None:
    """C-01 / C-02 / C-05 / C-10 / C-11。"""
    if start_at >= end_at:
        raise _biz("TIME_INVALID", "预约开始时间必须早于结束时间")

    # C-10：禁止跨天（含 23:00-24:00 这种结束落在次日 00:00 的写法）。
    if start_at.date() != end_at.date():
        raise _biz("CROSS_DAY_NOT_ALLOWED")

    # C-01：起止都必须落在 30 分钟网格上（秒 / 微秒也视为不合法）。
    for value in (start_at, end_at):
        if value.minute % SLOT_MINUTES or value.second or value.microsecond:
            raise _biz("TIME_GRANULARITY_INVALID")

    duration = int((end_at - start_at).total_seconds() // 60)
    if duration < MIN_DURATION_MINUTES:
        raise _biz("DURATION_TOO_SHORT")
    if duration > MAX_DURATION_MINUTES:
        raise _biz("DURATION_EXCEEDED")

    # C-05：不得早于当前，且不超过 72 小时。
    if start_at < now:
        raise _biz("TIME_IN_PAST")
    if start_at > now + timedelta(hours=MAX_ADVANCE_HOURS):
        raise _biz("WINDOW_EXCEEDED")


# --------------------------------------------------------------------------
# 2. 加锁读取（当前读）
# --------------------------------------------------------------------------
def _lock_venue(db: Session, venue_id: int) -> Venue:
    """锁场地行（锁序第 1 位），返回当前数据库最新状态。"""
    stmt = (
        select(Venue)
        .where(Venue.id == venue_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    venue = db.scalars(stmt).first()
    if venue is None:
        raise ApiError(Code.NOT_FOUND, "场地不存在", http_status=404)
    return venue


def _lock_user_row(db: Session, user_id: int) -> None:
    """锁当前用户行（锁序第 2 位）：把同一用户的并发创建串行化，保证配额统计准确。"""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())


def _lock_venue_children(db: Session, venue_id: int) -> tuple[list[VenueHours], list[VenueMaintenance], list[VenueSpecialRule]]:
    """加锁读取场地配置（开放时间 / 维护 / 特殊规则），规避 RR 快照读旧值。"""
    hours = list(
        db.scalars(
            select(VenueHours)
            .where(VenueHours.venue_id == venue_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    maintenances = list(
        db.scalars(
            select(VenueMaintenance)
            .where(VenueMaintenance.venue_id == venue_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    rules = list(
        db.scalars(
            select(VenueSpecialRule)
            .where(VenueSpecialRule.venue_id == venue_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    return hours, maintenances, rules


# --------------------------------------------------------------------------
# 3. 场地可用性（开放时间 / 维护 / 时段冲突）
# --------------------------------------------------------------------------
def _validate_open_hours(
    start_at: datetime, end_at: datetime, hours: list[VenueHours]
) -> None:
    """C-09：整个预约区间必须完整落在当天开放时间内。

    口径与 S4-2 空档查询一致：具体星期配置优先于 ``weekday IS NULL`` 的通用配置，
    相邻 / 重叠开放区间先合并，再判断「完整包含」。
    """
    weekday = start_at.weekday()
    specific = [h for h in hours if h.weekday == weekday]
    chosen = specific if specific else [h for h in hours if h.weekday is None]
    if not chosen:
        raise _biz("TIME_INVALID", "场地当日未配置开放时间")

    intervals = [
        (_minutes(h.open_time), _minutes(h.close_time))
        for h in chosen
        if _minutes(h.close_time) > _minutes(h.open_time)
    ]
    if not intervals:
        raise _biz("TIME_INVALID", "场地当日开放时间配置非法")

    day_origin = datetime.combine(start_at.date(), time())
    start_min = int((start_at - day_origin).total_seconds() // 60)
    end_min = int((end_at - day_origin).total_seconds() // 60)

    if not any(open_start <= start_min and end_min <= open_end for open_start, open_end in _merge_intervals(intervals)):
        raise _biz("TIME_INVALID", "预约时段不在场地开放时间内")


def _validate_no_maintenance(
    start_at: datetime, end_at: datetime, maintenances: list[VenueMaintenance]
) -> None:
    """C-09：不得与场地维护区间重叠（半开区间）。"""
    for item in maintenances:
        if start_at < item.end_at and end_at > item.start_at:
            raise _biz("VENUE_UNAVAILABLE", "预约时段与场地维护时间重叠")


def _validate_no_conflict(db: Session, venue_id: int, start_at: datetime, end_at: datetime) -> None:
    """C-03 / C-04：同场地与有效状态预约的重叠检测（相邻不算冲突）。

    场地行锁已持有，因此此处普通查询不会被并发写入穿透；
    仍用 ``FOR UPDATE`` 当前读，确保读到最新已提交的冲突记录。
    """
    stmt = (
        select(Booking.id)
        .where(
            Booking.venue_id == venue_id,
            Booking.status.in_(CONFLICT_BOOKING_STATUSES),
            Booking.start_at < end_at,
            Booking.end_at > start_at,
        )
        .with_for_update()
    )
    if db.scalars(stmt).first() is not None:
        raise _biz("SLOT_CONFLICT", "该时段已被预约")


def _validate_quota(db: Session, user_id: int, now: datetime) -> None:
    """C-12：同一学生最多 2 条有效未来预约（PENDING_APPROVAL / PENDING_CHECKIN）。

    用户行锁已持有，统计在锁内完成，避免并发下超额。
    必须用当前读（``FOR UPDATE``）而非普通 ``COUNT(*)``：调用方事务在
    ``get_current_user`` 阶段已建立 RR 快照，普通读会返回旧快照导致并发超额。
    """
    rows = db.scalars(
        select(Booking.id)
        .where(
            Booking.user_id == user_id,
            Booking.status.in_(QUOTA_BOOKING_STATUSES),
            Booking.start_at > now,
        )
        .with_for_update()
    ).all()
    if len(rows) >= MAX_ACTIVE_BOOKINGS:
        raise _biz("ACTIVE_BOOKING_LIMIT", f"最多同时持有 {MAX_ACTIVE_BOOKINGS} 个有效预约")


# --------------------------------------------------------------------------
# 4. 容量（D-10）
# --------------------------------------------------------------------------
def _validate_capacity(
    venue: Venue,
    payload: BookingCreateRequest,
    enabled_rules: list[VenueSpecialRule],
) -> None:
    """容量硬上限：不依赖特殊规则是否启用。"""
    participants = payload.expected_participants
    has_threshold_rule = any(r.rule_type == RULE_TYPE_PARTICIPANTS_THRESHOLD for r in enabled_rules)

    if venue.capacity is not None:
        if participants is None:
            raise _rule_input_invalid("场地已配置容量，必须提交预计参与人数（expected_participants）")
        if participants > venue.capacity:
            raise _biz(
                "CAPACITY_EXCEEDED",
                f"参与人数 {participants} 超过场地容量 {venue.capacity}",
            )
        return

    # capacity IS NULL：仅当启用了人数阈值规则时人数才必填。
    if has_threshold_rule and participants is None:
        raise _rule_input_invalid(
            "场地启用了人数阈值规则，必须提交预计参与人数（expected_participants）",
            rule_type=RULE_TYPE_PARTICIPANTS_THRESHOLD,
        )


# --------------------------------------------------------------------------
# 5. 特殊规则匹配（D-2）
# --------------------------------------------------------------------------
def _require_field(payload: BookingCreateRequest, field: str, rule_type: str) -> None:
    """字段必须「提交过」且非 null；false / [] 均视为有效输入。"""
    if field not in payload.model_fields_set or getattr(payload, field) is None:
        raise _rule_input_invalid(f"启用规则 {rule_type} 但缺少字段 {field}", rule_type=rule_type)


def _evaluate_rules(
    enabled_rules: list[VenueSpecialRule], payload: BookingCreateRequest
) -> list[dict]:
    """按启用规则逐条匹配，返回命中快照列表。

    任意一条命中即需审批；配置损坏 / 枚举非法 / 必填缺失一律 30018 并记录 ERROR，
    禁止静默跳过（fail-closed）。
    """
    matched: list[dict] = []

    for rule in enabled_rules:
        rule_type = rule.rule_type
        config = rule.config

        if not isinstance(config, dict):
            raise _rule_input_invalid("规则配置不是对象结构", rule_type=rule_type)

        if rule_type == RULE_TYPE_PARTICIPANTS_THRESHOLD:
            threshold = config.get("min_participants")
            if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold <= 0:
                raise _rule_input_invalid("min_participants 配置缺失或非正整数", rule_type=rule_type)
            _require_field(payload, "expected_participants", rule_type)
            if payload.expected_participants >= threshold:  # type: ignore[operator]
                matched.append(
                    {
                        "rule_type": rule_type,
                        "reason": f"参与人数 {payload.expected_participants} ≥ 阈值 {threshold}",
                    }
                )

        elif rule_type == RULE_TYPE_ACTIVITY_TYPE:
            allowed = config.get("activity_types")
            if not isinstance(allowed, list) or not allowed or not all(isinstance(t, str) for t in allowed):
                raise _rule_input_invalid("activity_types 配置缺失或结构非法", rule_type=rule_type)
            _require_field(payload, "activity_type", rule_type)
            if payload.activity_type not in ACTIVITY_TYPES:
                raise _rule_input_invalid(
                    f"activity_type 不在合法枚举内：{payload.activity_type}", rule_type=rule_type
                )
            if payload.activity_type in allowed:
                matched.append(
                    {"rule_type": rule_type, "reason": f"活动类型 {payload.activity_type} 命中审批条件"}
                )

        elif rule_type == RULE_TYPE_EXTERNAL_PARTICIPANTS:
            _require_field(payload, "has_external_participants", rule_type)
            if payload.has_external_participants is True:
                matched.append({"rule_type": rule_type, "reason": "存在校外人员"})

        elif rule_type == RULE_TYPE_SPECIAL_EQUIPMENT:
            allowed = config.get("equipment_types")
            if not isinstance(allowed, list) or not allowed or not all(isinstance(t, str) for t in allowed):
                raise _rule_input_invalid("equipment_types 配置缺失或结构非法", rule_type=rule_type)
            _require_field(payload, "requested_equipment", rule_type)
            requested = payload.requested_equipment or []
            for equipment in requested:
                if equipment not in EQUIPMENT_TYPES:
                    raise _rule_input_invalid(
                        f"requested_equipment 含非法枚举值：{equipment}", rule_type=rule_type
                    )
            hits = sorted(set(requested) & set(allowed))
            if hits:
                matched.append(
                    {"rule_type": rule_type, "reason": f"申请特殊设备 {'/'.join(hits)} 命中审批条件"}
                )

        else:
            # 未知规则类型属配置异常，保守拒绝而不是忽略。
            raise _rule_input_invalid(f"未知规则类型 {rule_type}")

    return matched


# --------------------------------------------------------------------------
# 6. 入口
# --------------------------------------------------------------------------
def create_booking(db: Session, *, user: User, payload: BookingCreateRequest) -> BookingCreateData:
    """创建预约（单一事务，异常全量回滚）。"""
    now = now_shanghai()
    start_at, end_at = payload.start_at, payload.end_at

    try:
        # 第一阶段：与场地无关的时间规则，不加锁。
        _validate_time_window(start_at, end_at, now)

        # 第二阶段：按锁序加锁并做场地相关校验。
        venue = _lock_venue(db, payload.venue_id)
        _lock_user_row(db, user.id)

        if venue.status != VENUE_STATUS_ENABLED:
            raise _biz("VENUE_UNAVAILABLE", "场地已停用，无法预约")

        hours, maintenances, rules = _lock_venue_children(db, venue.id)
        _validate_open_hours(start_at, end_at, hours)
        _validate_no_maintenance(start_at, end_at, maintenances)
        _validate_no_conflict(db, venue.id, start_at, end_at)
        _validate_quota(db, user.id, now)

        enabled_rules = [rule for rule in rules if rule.is_enabled]
        _validate_capacity(venue, payload, enabled_rules)
        matched = _evaluate_rules(enabled_rules, payload)

        requires_approval = bool(matched)
        status = BOOKING_STATUS_PENDING_APPROVAL if requires_approval else BOOKING_STATUS_PENDING_CHECKIN
        matched_snapshot = {
            "evaluated_at": format_shanghai(now),
            "requires_approval": requires_approval,
            "matched": matched,
        }

        booking = Booking(
            # 第一段：临时唯一编号，仅用于拿到自增主键。
            booking_no=_TEMP_BOOKING_NO_PREFIX + uuid.uuid4().hex[:31],
            venue_id=venue.id,
            user_id=user.id,
            start_at=start_at,
            end_at=end_at,
            status=status,
            expected_participants=payload.expected_participants,
            activity_type=payload.activity_type,
            has_external_participants=payload.has_external_participants,
            requested_equipment=payload.requested_equipment,
            matched_rules=matched_snapshot,
        )
        db.add(booking)
        db.flush()  # 取得自增 id

        # 第二段：按 Q5 规则生成正式编号（超出六位不截断）。
        booking.booking_no = f"{_BOOKING_NO_PREFIX}{start_at:%Y%m%d}{booking.id:06d}"
        db.flush()  # 触发唯一约束校验

        venue_name = venue.name
        result = BookingCreateData.build(
            booking_id=booking.id,
            booking_no=booking.booking_no,
            venue_id=booking.venue_id,
            venue_name=venue_name,
            user_id=booking.user_id,
            start_at=booking.start_at,
            end_at=booking.end_at,
            status=booking.status,
            requires_approval=requires_approval,
            matched_rules=matched,
            expected_participants=booking.expected_participants,
            activity_type=booking.activity_type,
            has_external_participants=booking.has_external_participants,
            requested_equipment=booking.requested_equipment,
            created_at=booking.created_at,
        )
        db.commit()
        logger.info(
            "booking created: id=%s no=%s venue=%s user=%s status=%s",
            booking.id, booking.booking_no, booking.venue_id, booking.user_id, booking.status,
        )
        return result

    except ApiError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        logger.warning("booking create integrity error, retryable", exc_info=True)
        raise _biz("SLOT_CONFLICT", "预约编号或时段冲突，请重试") from None
    except OperationalError:
        db.rollback()
        logger.exception("booking create operational error")
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from None


# --------------------------------------------------------------------------
# S4-4：本人预约列表与详情（只读）
# --------------------------------------------------------------------------

def list_my_bookings(
    db: Session,
    *,
    user_id: int,
    page: int,
    page_size: int,
    status: str | None,
) -> tuple[list[Booking], int]:
    """查询本人预约列表（分页 + 可选状态筛选）。

    - 数据隔离：强制以 user_id 过滤，与当前登录用户绑定，不信任客户端；
    - 场地名称：一次 JOIN Venue 完成关联，避免逐条 N+1 查询；
    - 稳定排序：``start_at DESC, id DESC``（同开始时间按主键倒序兜底，
      保证分页在数据未变化时结果稳定）；
    - 数据库分页：``offset/limit`` 下推到 SQL，不在 Python 层做全量分页。
    """
    base = (
        db.query(Booking)
        .join(Venue, Booking.venue_id == Venue.id)
        .filter(Booking.user_id == user_id)
    )
    if status:
        base = base.filter(Booking.status == status)

    total = base.count()

    items = (
        base.order_by(Booking.start_at.desc(), Booking.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return items, total


def get_my_booking(db: Session, *, user_id: int, booking_id: int) -> Booking | None:
    """查询本人单条预约详情。

    - 仅返回 ``booking_id`` 与 ``user_id`` 同时匹配的记录；
    - 越权 / 不存在统一返回 None，由调用方映射为 404，避免泄露存在性差异；
    - 场地名称通过 JOIN 一并取出，避免详情页二次查询。
    """
    return (
        db.query(Booking)
        .join(Venue, Booking.venue_id == Venue.id)
        .filter(Booking.id == booking_id, Booking.user_id == user_id)
        .first()
    )
