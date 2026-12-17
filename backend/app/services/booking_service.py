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
from app.core.config import settings
from app.core.responses import ApiError
from app.services.qr_credential import validate_credential
from app.services.numeric_code import find_valid_numeric_code
from app.core.special_rules import (
    ACTIVITY_TYPES,
    EQUIPMENT_TYPES,
    RULE_TYPE_ACTIVITY_TYPE,
    RULE_TYPE_EXTERNAL_PARTICIPANTS,
    RULE_TYPE_PARTICIPANTS_THRESHOLD,
    RULE_TYPE_SPECIAL_EQUIPMENT,
)
from app.core.time_utils import format_shanghai, now_shanghai
from app.models.audit_log import AuditLog
from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_REJECTED,
    CONFLICT_BOOKING_STATUSES,
    QUOTA_BOOKING_STATUSES,
)
from app.models.credit import CreditAccount, CreditRecord
from app.models.venue_qr_credential import VenueQrCredential
from app.models.venue_numeric_code import VenueNumericCode
from app.models.user import User
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_special_rule import VenueSpecialRule
from app.schemas.booking import (
    BookingCancelData,
    BookingCreateData,
    BookingCreateRequest,
    BookingFinishData,
    DECISION_APPROVE,
    DECISION_REJECT,
)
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

# ---- S4-5 取消 / 提前结束信用参数（与业务规则卡第 6 项、契约 4.3 / 6.2 一致）----
CANCEL_GRACE_MINUTES = 30      # 取消宽限：距开始 ≥30 分钟不扣分
CANCEL_LATE_DEDUCTION = -5     # 距开始不足 30 分钟取消扣分
FINISH_CREDIT_AWARD = 5        # 正常完成 / 提前结束奖励
CREDIT_SCORE_MIN = 0           # 积分下限
CREDIT_SCORE_MAX = 100         # 积分上限

# 信用变动类型（与 credit.py 模型 CheckConstraint 严格一致）。
CREDIT_TYPE_COMPLETE = "COMPLETE"
CREDIT_TYPE_CANCEL_LATE = "CANCEL_LATE"

# 审计动作类型（只追加，不可变）。
AUDIT_ACTION_CANCEL = "booking_cancel"
AUDIT_ACTION_FINISH = "booking_finish"
AUDIT_ACTION_APPROVE = "booking_approve"
AUDIT_ACTION_REJECT = "booking_reject"
AUDIT_ACTION_CHECKIN = "booking_checkin"

# ---- S5-1 签到时间窗口（依据需求说明书 V1.2 §4.1.3，含两端边界）----
CHECKIN_EARLY_MINUTES = 10    # 预约开始前 10 分钟允许签到
CHECKIN_LATE_MINUTES = 20     # 预约开始后 20 分钟允许签到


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

        # S6-2：停权拦截（后端强制，隐藏前端按钮不可绕过）。
        # 在锁用户行后、创建预约前检查信用账户是否处于有效停权期。
        account = _lock_credit_account(db, user.id)
        if account is not None and account.suspended_until is not None and account.suspended_until > now:
            raise _biz(
                "SUSPENDED",
                f"账号处于停权期，{format_shanghai(account.suspended_until)} 后恢复预约资格",
            )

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
        # 阶段七：历史测试/压测场地（LEGACY）的预约不属于真实学生体验，
        # 从学生「我的预约」列表排除；数据仍保留供管理端/测试分析，不删除。
        .filter(Venue.source != "LEGACY")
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


# --------------------------------------------------------------------------
# S4-5：取消预约 / 提前结束（状态变更 + 信用 + 审计，单一事务）
# --------------------------------------------------------------------------

def _lock_booking(db: Session, booking_id: int) -> Booking | None:
    """当前读锁定目标预约行（锁序第 3 位），返回最新已提交状态。

    仅在调用方已持有 Venue / User 行锁之后调用，遵守与 S4-3 一致的锁序，
    避免与预约创建（Venue -> User -> 冲突预约行）发生死锁。
    """
    stmt = (
        select(Booking)
        .where(Booking.id == booking_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return db.scalars(stmt).first()


def _lock_credit_account(db: Session, user_id: int) -> CreditAccount | None:
    """当前读锁定信用账户行（锁序第 4 位）。"""
    stmt = (
        select(CreditAccount)
        .where(CreditAccount.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return db.scalars(stmt).first()


def _apply_credit_change(
    db: Session,
    *,
    user_id: int,
    change: int,
    credit_type: str,
    reason: str,
    booking_id: int,
) -> int:
    """在同一事务内更新信用余额并追加流水，返回变动后余额。

    - 余额夹取到 [0, 100]；
    - 同时写入 CreditRecord（type/change/balance_after/reason/related_booking_id）；
    - 账户缺失视为数据异常（500），不回退部分写入由外层整体回滚保证。
    """
    account = _lock_credit_account(db, user_id)
    if account is None:
        raise ApiError(Code.INTERNAL_ERROR, "信用账户不存在", http_status=500)

    new_score = max(CREDIT_SCORE_MIN, min(CREDIT_SCORE_MAX, account.score + change))
    actual_change = new_score - account.score

    account.score = new_score
    db.add(
        CreditRecord(
            user_id=user_id,
            type=credit_type,
            change=actual_change,
            balance_after=new_score,
            reason=reason,
            related_booking_id=booking_id,
        )
    )
    return new_score


def _write_audit(
    db: Session,
    *,
    operator_id: int,
    action: str,
    booking_id: int,
    detail: str,
) -> None:
    """追加操作审计日志（与业务变更同事务提交）。"""
    db.add(
        AuditLog(
            operator_id=operator_id,
            action=action,
            target_type="booking",
            target_id=booking_id,
            detail=detail,
        )
    )


def cancel_booking(db: Session, *, user: User, booking_id: int) -> BookingCancelData:
    """取消本人预约（C-08）。

    - 仅本人预约；越权 / 不存在统一 404（不泄露存在性）；
    - 仅 ``PENDING_APPROVAL`` / ``PENDING_CHECKIN`` 可取消；
    - 预约已开始一律拒绝（不允许绕过签到 / 爽约流程）；
    - 距开始 ≥30 分钟不扣分，不足 30 分钟扣 -5，恰好 30 分钟不扣分；
    - 状态变更、信用余额、信用流水、审计日志在同一事务提交。
    """
    now = now_shanghai()

    # 先无锁定位 venue_id（仅用于锁序，不作为业务判定依据）。
    probe = (
        db.query(Booking.venue_id, Booking.user_id)
        .filter(Booking.id == booking_id)
        .first()
    )
    if probe is None or probe.user_id != user.id:
        # 越权与不存在统一 404，避免泄露他人预约存在性。
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    try:
        # 锁序：Venue -> User -> Booking（与 S4-3 一致）。
        _lock_venue(db, probe.venue_id)
        _lock_user_row(db, user.id)
        booking = _lock_booking(db, booking_id)
        if booking is None:
            raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

        # 在锁内重新校验所有者（当前读，不依赖旧快照）。
        if booking.user_id != user.id:
            raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

        # 状态机：仅两种待处理状态可取消。
        if booking.status not in (BOOKING_STATUS_PENDING_APPROVAL, BOOKING_STATUS_PENDING_CHECKIN):
            raise _biz("STATE_INVALID", "当前预约状态不允许取消")

        # 时间规则：预约开始后禁止普通取消。
        if now >= booking.start_at:
            raise _biz("STATE_INVALID", "预约已开始，无法取消")

        # 积分规则（C-08）：恰好 30 分钟不扣分，不足 30 分钟扣 -5。
        minutes_until_start = int((booking.start_at - now).total_seconds() // 60)
        if minutes_until_start >= CANCEL_GRACE_MINUTES:
            deduction = 0
            credit_type = None
        else:
            deduction = CANCEL_LATE_DEDUCTION
            credit_type = CREDIT_TYPE_CANCEL_LATE

        # 更新预约状态。
        booking.status = BOOKING_STATUS_CANCELLED
        booking.credit_deduction = deduction if deduction < 0 else 0

        # 信用变动（仅扣分时记流水；0 分取消不产生流水）。
        if credit_type is not None:
            _apply_credit_change(
                db,
                user_id=user.id,
                change=deduction,
                credit_type=credit_type,
                reason=f"预约开始前不足 {CANCEL_GRACE_MINUTES} 分钟取消",
                booking_id=booking.id,
            )

        _write_audit(
            db,
            operator_id=user.id,
            action=AUDIT_ACTION_CANCEL,
            booking_id=booking.id,
            detail=f"取消预约 {booking.booking_no}，扣分 {deduction}",
        )

        db.commit()
        logger.info(
            "booking cancelled: id=%s no=%s user=%s deduction=%s",
            booking.id, booking.booking_no, user.id, deduction,
        )
        return BookingCancelData(
            id=booking.id,
            status=booking.status,
            credit_deduction=deduction,
        )

    except ApiError:
        db.rollback()
        raise
    except OperationalError:
        db.rollback()
        logger.exception("booking cancel operational error")
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from None


def finish_booking(db: Session, *, user: User, booking_id: int) -> BookingFinishData:
    """提前结束本人预约（仅 CHECKED_IN）。

    - 仅本人预约；越权 / 不存在统一 404；
    - 仅 ``CHECKED_IN`` 状态可提前结束，其他状态一律拒绝；
    - 实际结束时间由服务端 ``now_shanghai()`` 获取，不信任客户端；
    - 转 ``COMPLETED``，奖励 +5 分（上限 100）；
    - 状态变更、信用余额、信用流水、审计日志在同一事务提交。
    """
    now = now_shanghai()

    probe = (
        db.query(Booking.venue_id, Booking.user_id)
        .filter(Booking.id == booking_id)
        .first()
    )
    if probe is None or probe.user_id != user.id:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    try:
        _lock_venue(db, probe.venue_id)
        _lock_user_row(db, user.id)
        booking = _lock_booking(db, booking_id)
        if booking is None:
            raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

        if booking.user_id != user.id:
            raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

        if booking.status != BOOKING_STATUS_CHECKED_IN:
            raise _biz("STATE_INVALID", "当前预约状态不允许提前结束")

        # 实际结束时间必须晚于预约开始时间（数据异常则拒绝）。
        if now <= booking.start_at:
            raise _biz("STATE_INVALID", "预约尚未开始，无法提前结束")

        booking.status = BOOKING_STATUS_COMPLETED
        booking.actual_end_at = now

        new_score = _apply_credit_change(
            db,
            user_id=user.id,
            change=FINISH_CREDIT_AWARD,
            credit_type=CREDIT_TYPE_COMPLETE,
            reason="提前结束预约",
            booking_id=booking.id,
        )

        _write_audit(
            db,
            operator_id=user.id,
            action=AUDIT_ACTION_FINISH,
            booking_id=booking.id,
            detail=f"提前结束预约 {booking.booking_no}",
        )

        db.commit()
        logger.info(
            "booking finished: id=%s no=%s user=%s actual_end=%s",
            booking.id, booking.booking_no, user.id, now,
        )
        return BookingFinishData(
            id=booking.id,
            status=booking.status,
            actual_end_at=format_shanghai(booking.actual_end_at),
            credit_added=FINISH_CREDIT_AWARD,
        )

    except ApiError:
        db.rollback()
        raise
    except OperationalError:
        db.rollback()
        logger.exception("booking finish operational error")
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from None


# ==========================================================================
# S4-6：特殊预约审批（待审批列表 + 审批通过/拒绝 + 审批前场地可用性复核）
# ==========================================================================

def _admin_venue_scope(admin: User) -> set[int] | None:
    """计算管理员的可见场地集合。

    - VENUE_ADMIN：返回授权的 venue_id 集合；
    - COLLEGE_ADMIN：返回 None（表示「全院」，由调用方按 college_id 过滤）；
    - 其他：空集合（无可见场地）。
    """
    from app.core import scopes as _scopes

    if _scopes.has_role(admin, _scopes.ROLE_COLLEGE_ADMIN):
        return None  # 全院范围，由 college_id 过滤
    if _scopes.has_role(admin, _scopes.ROLE_VENUE_ADMIN):
        return _scopes.venue_admin_scope(admin)
    return set()


def list_pending_bookings(
    db: Session,
    *,
    admin: User,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    """查询待审批预约列表（仅 PENDING_APPROVAL，按管理员权限范围过滤）。

    - VENUE_ADMIN：仅返回授权场地集合内的预约；
    - COLLEGE_ADMIN：仅返回所属学院场地内的预约；
    - 数据库分页，稳定排序（created_at ASC, id ASC）；
    - 场地名称 + 申请人信息一次 JOIN 关联，避免 N+1。
    """
    from app.models.user import User as _User

    base = (
        db.query(Booking, Venue, _User)
        .join(Venue, Booking.venue_id == Venue.id)
        .join(_User, Booking.user_id == _User.id)
        .filter(Booking.status == BOOKING_STATUS_PENDING_APPROVAL)
    )

    # 权限范围过滤
    venue_scope = _admin_venue_scope(admin)
    if venue_scope is not None:
        # VENUE_ADMIN：按授权场地集合过滤
        if not venue_scope:
            # 无授权场地 → 空结果
            return [], 0
        base = base.filter(Booking.venue_id.in_(venue_scope))
    else:
        # COLLEGE_ADMIN：按学院过滤
        college_id = admin.college_id
        if college_id is None:
            return [], 0
        base = base.filter(Venue.college_id == college_id)

    total = base.count()
    rows = (
        base.order_by(Booking.created_at.asc(), Booking.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = [
        {
            "id": b.id,
            "booking_no": b.booking_no,
            "venue_id": b.venue_id,
            "venue_name": v.name,
            "user_id": b.user_id,
            "user_name": u.name,
            "student_no": u.student_no,
            "start_at": format_shanghai(b.start_at),
            "end_at": format_shanghai(b.end_at),
            "status": b.status,
            "expected_participants": b.expected_participants,
            "activity_type": b.activity_type,
            "has_external_participants": b.has_external_participants,
            "requested_equipment": b.requested_equipment,
            "matched_rules": b.matched_rules,
            "created_at": format_shanghai(b.created_at) if b.created_at else None,
        }
        for b, v, u in rows
    ]
    return items, total


def _validate_approval_conflict(
    db: Session,
    *,
    venue_id: int,
    start_at: datetime,
    end_at: datetime,
    exclude_booking_id: int,
) -> None:
    """审批通过前：检查同场地是否有其他有效预约冲突（排除待审批预约自身）。

    CONFLICT_BOOKING_STATUSES 含 PENDING_APPROVAL，因此待审批预约自身占着时段；
    审批通过时需确认除自身外没有其他冲突预约。
    """
    stmt = (
        select(Booking.id)
        .where(
            Booking.venue_id == venue_id,
            Booking.id != exclude_booking_id,
            Booking.status.in_(CONFLICT_BOOKING_STATUSES),
            Booking.start_at < end_at,
            Booking.end_at > start_at,
        )
        .with_for_update()
    )
    if db.scalars(stmt).first() is not None:
        raise _biz("SLOT_CONFLICT", "审批复核失败：该时段已被其他预约占用")


def approve_booking(
    db: Session,
    *,
    admin: User,
    booking_id: int,
    decision: str,
    comment: str | None,
) -> dict:
    """审批预约（APPROVE / REJECT）。

    - 仅 PENDING_APPROVAL 可审批；其他状态返回 30011；
    - 管理员须有该场地管理权限（VENUE_ADMIN 授权范围 / COLLEGE_ADMIN 学院范围）；
    - APPROVE 前重新复核场地可用性（ENABLED / 开放时间 / 维护 / 冲突）；
    - 审批人、时间、意见、审计日志与状态变更同事务提交；
    - 幂等：状态机保证（重复审批返回 30011）。
    """
    from app.core import scopes as _scopes

    now = now_shanghai()

    # 先无锁定位 venue_id / user_id（仅用于锁序与权限初判）。
    probe = (
        db.query(Booking.venue_id, Booking.user_id, Booking.status)
        .filter(Booking.id == booking_id)
        .first()
    )
    if probe is None:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    # 权限初判（锁前快速拒绝，减少无效加锁）。
    venue_scope = _admin_venue_scope(admin)
    if venue_scope is not None:
        # VENUE_ADMIN
        if probe.venue_id not in venue_scope:
            raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)
    else:
        # COLLEGE_ADMIN：需检查场地是否属于其学院（锁前初判，锁内复核）。
        if admin.college_id is None:
            raise ApiError(Code.FORBIDDEN, "无权限审批该预约", http_status=403)

    try:
        # 锁序：Venue → User（申请人）→ Booking（与 S4-3/S4-5 一致）。
        venue = _lock_venue(db, probe.venue_id)

        # COLLEGE_ADMIN 锁内复核学院范围（当前读）。
        if venue_scope is None and admin.college_id is not None:
            if venue.college_id != admin.college_id:
                raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

        _lock_user_row(db, probe.user_id)
        booking = _lock_booking(db, booking_id)
        if booking is None:
            raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

        # 锁内重新校验状态（当前读，不依赖旧快照）。
        if booking.status != BOOKING_STATUS_PENDING_APPROVAL:
            raise _biz("STATE_INVALID", "当前预约状态不允许审批")

        if decision == DECISION_APPROVE:
            # ---- 审批通过：重新复核场地可用性 ----
            if venue.status != VENUE_STATUS_ENABLED:
                raise _biz("VENUE_UNAVAILABLE", "审批复核失败：场地已停用")

            hours, maintenances, _ = _lock_venue_children(db, venue.id)
            _validate_open_hours(booking.start_at, booking.end_at, hours)
            _validate_no_maintenance(booking.start_at, booking.end_at, maintenances)
            _validate_approval_conflict(
                db,
                venue_id=venue.id,
                start_at=booking.start_at,
                end_at=booking.end_at,
                exclude_booking_id=booking.id,
            )

            # 预约已开始则保守拒绝批准（不允许审批一个已经过了开始时间的预约）。
            if now >= booking.start_at:
                raise _biz("STATE_INVALID", "预约已开始，无法批准")

            booking.status = BOOKING_STATUS_PENDING_CHECKIN
            audit_action = AUDIT_ACTION_APPROVE
            audit_detail = f"审批通过预约 {booking.booking_no}"
        else:
            # ---- 审批拒绝 ----
            booking.status = BOOKING_STATUS_REJECTED
            audit_action = AUDIT_ACTION_REJECT
            audit_detail = f"审批拒绝预约 {booking.booking_no}"

        # 写入审批人、时间、意见。
        booking.approved_by = admin.id
        booking.approved_at = now
        booking.approve_comment = comment

        # 审计日志（同事务）。
        _write_audit(
            db,
            operator_id=admin.id,
            action=audit_action,
            booking_id=booking.id,
            detail=audit_detail + (f"，意见：{comment}" if comment else ""),
        )

        db.commit()
        logger.info(
            "booking %s: id=%s no=%s admin=%s status=%s",
            "approved" if decision == DECISION_APPROVE else "rejected",
            booking.id, booking.booking_no, admin.id, booking.status,
        )
        return {
            "id": booking.id,
            "status": booking.status,
            "approver_id": admin.id,
            "approver_name": admin.name,
            "approved_at": format_shanghai(booking.approved_at),
            "comment": comment,
        }

    except ApiError:
        db.rollback()
        raise
    except OperationalError:
        db.rollback()
        logger.exception("booking approve operational error")
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from None


# ==========================================================================
# S5-1：扫码签到（本人 PENDING_CHECKIN -> CHECKED_IN）
# ==========================================================================

def _get_valid_credential(
    db: Session, *, token: str, venue_id: int
) -> VenueQrCredential:
    """校验签到凭证（S5-1-A：服务端 fail-closed 联合门控）。

    从真实 MySQL 读取凭证行后，交给 ``services.qr_credential.validate_credential``
    对 ``APP_ENV × mode × issuance × is_active × expires_at × venue_id`` 联合校验：

    - development 测试码仅在 ``development`` / ``test`` 环境允许，
      ``APP_ENV=production`` 一律拒绝；
    - 未知环境 / 缺少 mode / 非法 mode / legacy 来源不明凭证一律拒绝；
    - 正式凭证必须显式 ``mode=production`` + 可信签发来源 + 有效 + 未过期 + 场地匹配；
    - 所有拒绝统一返回 30013（QR_VENUE_MISMATCH），不区分具体原因，防凭证探测。

    日志只记录凭证 ID 与 reason，绝不输出 token / 口令 / JWT Secret / 数据库密码。
    """
    now = now_shanghai()
    # 这里不把 mode / issuance 放进 SQL 过滤条件：即使是「应当被拒绝」的行，
    # 也必须走同一套服务端判定逻辑，避免 SQL 层隐式放行或绕过审计。
    cred = (
        db.query(VenueQrCredential)
        .filter(VenueQrCredential.token == token)
        .first()
    )
    if cred is None:
        raise _biz("QR_VENUE_MISMATCH", "二维码场地与预约不匹配")

    allowed, reason = validate_credential(
        app_env=settings.app_env,
        mode=cred.mode,
        issuance=cred.issuance,
        is_active=cred.is_active,
        expires_at=cred.expires_at,
        venue_id=cred.venue_id,
        expected_venue_id=venue_id,
        now=now,
    )
    if not allowed:
        logger.warning(
            "checkin credential rejected: credential_id=%s reason=%s app_env=%s venue_id=%s",
            cred.id, reason, settings.app_env, venue_id,
        )
        raise _biz("QR_VENUE_MISMATCH", "二维码场地与预约不匹配")
    return cred


def _complete_checkin(
    db: Session,
    *,
    user: User,
    booking: Booking,
    now: datetime,
    credential_value: str,
    method: str,
) -> dict:
    """签到状态转换统一核心（二维码与数字码共用）。

    前置：调用方已持有 Venue -> User -> Booking 锁，且已通过：
    - 预约归属当前用户；
    - 状态为 PENDING_CHECKIN；
    - 请求 venue_id 与预约 venue_id 一致；
    - 凭证 / 数字码有效且绑定场地；
    - 时间窗口校验。

    本函数只负责**最终状态转换**，保证二维码与数字码两种入口落到
    同一套逻辑，杜绝两套签到规则漂移：

    - 状态 PENDING_CHECKIN -> CHECKED_IN；
    - 写服务端时间 check_in_at；
    - 写 BookingCheckin（记录凭证值，用于审计追溯）；
    - 写审计日志；
    - 同一事务提交。

    method 取值约定：``qr``（二维码） / ``numeric``（数字码），
    仅用于审计 detail 与日志，不参与业务判定。
    """
    method_label = "扫码" if method == "qr" else "数字码"

    booking.status = BOOKING_STATUS_CHECKED_IN
    booking.check_in_at = now

    db.add(
        BookingCheckin(
            booking_id=booking.id,
            qr_token=credential_value,
            check_in_at=now,
        )
    )

    _write_audit(
        db,
        operator_id=user.id,
        action=AUDIT_ACTION_CHECKIN,
        booking_id=booking.id,
        detail=f"{method_label}签到预约 {booking.booking_no}（场地 {booking.venue_id}）",
    )

    db.commit()
    logger.info(
        "booking checked in: id=%s no=%s user=%s method=%s check_in_at=%s",
        booking.id, booking.booking_no, user.id, method, now,
    )
    return {
        "id": booking.id,
        "status": booking.status,
        "check_in_at": format_shanghai(booking.check_in_at),
    }


def _checkin_precheck(
    db: Session,
    *,
    user: User,
    booking_id: int,
    venue_id: int,
) -> tuple[Booking, datetime]:
    """签到前置校验（二维码与数字码共用）：锁序 + 归属 + 状态 + 场地 + 时间窗口。

    锁序：Venue -> User -> Booking（与 S4-3/S4-5/S4-6 一致，无锁序反转）。

    返回 ``(booking, now)``，此时已持有预约行锁，后续凭证校验与状态转换
    均在同一事务内完成，保证并发下同一预约仅发生一次有效状态转换。
    """
    now = now_shanghai()

    # 先无锁定位 venue_id / user_id（仅用于锁序与越权初判）。
    probe = (
        db.query(Booking.venue_id, Booking.user_id)
        .filter(Booking.id == booking_id)
        .first()
    )
    if probe is None or probe.user_id != user.id:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    _lock_venue(db, probe.venue_id)
    _lock_user_row(db, user.id)
    booking = _lock_booking(db, booking_id)
    if booking is None:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    # 锁内重新校验所有者（当前读）。
    if booking.user_id != user.id:
        raise ApiError(Code.NOT_FOUND, "预约不存在", http_status=404)

    # 状态机：仅 PENDING_CHECKIN 可签到（二维码 / 数字码同一口径）。
    if booking.status != BOOKING_STATUS_PENDING_CHECKIN:
        raise _biz("STATE_INVALID", "当前预约状态不允许签到")

    # 请求 venue_id 与预约 venue_id 一致（防伪造 venue_id）。
    if venue_id != booking.venue_id:
        raise _biz("QR_VENUE_MISMATCH", "二维码/数字码场地与预约不匹配")

    # 时间窗口（含两端边界，服务端北京时间）。
    early_boundary = booking.start_at - timedelta(minutes=CHECKIN_EARLY_MINUTES)
    late_boundary = booking.start_at + timedelta(minutes=CHECKIN_LATE_MINUTES)
    if now < early_boundary:
        raise _biz("CHECKIN_TOO_EARLY", "预约开始前 10 分钟才可签到")
    if now > late_boundary:
        raise _biz("CHECKIN_TOO_LATE", "预约开始后 20 分钟签到已截止")

    return booking, now


def checkin_booking(
    db: Session,
    *,
    user: User,
    booking_id: int,
    venue_id: int,
    qr_token: str,
) -> dict:
    """本人扫码签到（S5-1，二维码主入口）。

    校验顺序（与契约 §6.1、需求 V1.2 §4.1.3 一致）：
    1. 预约属于当前用户（越权 / 不存在统一 404）；
    2. 凭证有效且绑定场地（无效 / 场地不匹配统一 30013）；
    3. 预约状态必须为 PENDING_CHECKIN（其他状态 30011）；
    4. 请求 venue_id 与预约 venue_id 一致（30013）；
    5. 当前时间在签到窗口内（早于开始前 10 分钟 30014 / 晚于开始后 20 分钟 30015）；
    6. 通过后由统一核心 ``_complete_checkin`` 完成状态转换。

    时间一律由 ``now_shanghai()`` 生成，不信任客户端；禁止客户端提交
    user_id / check_in_at / status（Schema 已 extra=forbid）。
    """
    try:
        booking, now = _checkin_precheck(
            db, user=user, booking_id=booking_id, venue_id=venue_id
        )
        # 二维码凭证校验（绑定场地 + 有效 + 未过期）。
        _get_valid_credential(db, token=qr_token, venue_id=booking.venue_id)
        return _complete_checkin(
            db, user=user, booking=booking, now=now,
            credential_value=qr_token, method="qr",
        )
    except ApiError:
        db.rollback()
        raise
    except OperationalError:
        db.rollback()
        logger.exception("booking checkin operational error")
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from None


def checkin_booking_by_numeric_code(
    db: Session,
    *,
    user: User,
    booking_id: int,
    venue_id: int,
    code: str,
) -> dict:
    """本人数字码签到（签到双通道：数字码备用入口）。

    与二维码签到复用同一套前置校验（``_checkin_precheck``）与状态转换
    （``_complete_checkin``），仅凭证判定不同——改为数字码校验：

    - 数字码存在、有效、未过期、绑定本场地、未使用、未超错误次数；
    - 校验失败累加 ``failed_attempts``（错误次数限制）；
    - 校验通过标记 ``used_at``（一次性，不可重复签到）。

    任一拒绝统一 30013；时间窗口 / 状态机与二维码完全一致。
    """
    try:
        booking, now = _checkin_precheck(
            db, user=user, booking_id=booking_id, venue_id=venue_id
        )
        # 数字码校验（fail-closed，任一不满足抛 30013）。
        numeric_code = find_valid_numeric_code(
            db, code=code, venue_id=booking.venue_id, now=now
        )
        # 标记一次性消费（同一事务内与状态转换一起提交）。
        numeric_code.used_at = now
        numeric_code.failed_attempts = 0  # 成功后清零，防止残留错误计数误导。
        return _complete_checkin(
            db, user=user, booking=booking, now=now,
            credential_value=code, method="numeric",
        )
    except ApiError:
        db.rollback()
        raise
    except OperationalError:
        db.rollback()
        logger.exception("booking numeric checkin operational error")
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from None
