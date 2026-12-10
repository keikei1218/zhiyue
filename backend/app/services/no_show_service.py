"""S5-2：NO_SHOW 自动爽约结算（单条预约独立事务）。

业务规则来源：业务规则卡 V1.1 > 需求说明书 V1.2（C-06/C-07）> 总文档建议。
本模块只做「单条预约」的领域事务；候选扫描、调度、单实例锁在
``app/tasks/no_show.py``，两者解耦，不绑定 Uvicorn 生命周期。

触发条件（全部满足，服务端北京时间）：
1. ``booking.status == PENDING_CHECKIN``；
2. ``check_in_at IS NULL`` 且无 BookingCheckin 记录；
3. ``now_shanghai() > start_at + 20min``（严格超过；恰好 +20min 仍可签到）；
4. 预约记录仍存在；
5. 尚无 NO_SHOW 结算记录。

锁序（与 S4-3 / S4-5 / S4-6 / S5-1 完全一致，禁止反转）：
    Venue -> User -> Booking -> CreditAccount

单条事务内完成：状态 NO_SHOW + 实际扣分 + CreditRecord + AuditLog +
NoShowSettlement（booking_id 唯一约束）+ 必要时 7 天停权，一次 commit。
任一步失败整体 rollback，绝不允许「状态变了但没扣分」或「扣了分但状态没变」。

幂等：Booking 行锁 + 锁内状态复核 + 结算表唯一约束三重保证；
两个 worker 同时扫到同一预约时，第二个会看到 NO_SHOW / 已有结算并跳过。
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.time_utils import format_shanghai, now_shanghai
from app.models.audit_log import AuditLog
from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import (
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_CHECKIN,
)
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.services.booking_service import (
    CREDIT_SCORE_MIN,
    _lock_booking,
    _lock_credit_account,
    _lock_user_row,
    _lock_venue,
)

logger = logging.getLogger("app.no_show")

# ---- 业务参数（业务规则卡 V1.1 / 需求 V1.2 §4.1.3）----
NO_SHOW_GRACE_MINUTES = 20        # 签到窗口：start_at + 20min（含边界）
NO_SHOW_DEDUCTION = 20            # 爽约扣分
CREDIT_TYPE_NO_SHOW = "NO_SHOW"   # 与 credit.py CheckConstraint 一致
AUDIT_ACTION_NO_SHOW = "booking_no_show"
SUSPENSION_THRESHOLD = 50         # 扣分后 <=50 触发停权
SUSPENSION_DAYS = 7               # 停权 7 天

# 结算结果（worker 用它统计 成功 / 跳过 / 失败）。
OUTCOME_SETTLED = "SETTLED"
OUTCOME_SKIPPED_NOT_FOUND = "SKIPPED_NOT_FOUND"
OUTCOME_SKIPPED_STATE = "SKIPPED_STATE"
OUTCOME_SKIPPED_CHECKED_IN = "SKIPPED_CHECKED_IN"
OUTCOME_SKIPPED_INCONSISTENT = "SKIPPED_INCONSISTENT"
OUTCOME_SKIPPED_TOO_EARLY = "SKIPPED_TOO_EARLY"
OUTCOME_SKIPPED_ALREADY_SETTLED = "SKIPPED_ALREADY_SETTLED"
OUTCOME_ERROR = "ERROR"

SKIPPED_OUTCOMES: frozenset[str] = frozenset(
    o for o in (
        OUTCOME_SKIPPED_NOT_FOUND, OUTCOME_SKIPPED_STATE, OUTCOME_SKIPPED_CHECKED_IN,
        OUTCOME_SKIPPED_INCONSISTENT, OUTCOME_SKIPPED_TOO_EARLY,
        OUTCOME_SKIPPED_ALREADY_SETTLED,
    )
)


@dataclass(frozen=True)
class NoShowResult:
    """单条预约结算结果（结构化日志与 worker 统计用）。"""

    booking_id: int
    outcome: str
    detail: str = ""
    before_score: int | None = None
    after_score: int | None = None
    deducted: int = 0
    suspension_applied: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def settled(self) -> bool:
        return self.outcome == OUTCOME_SETTLED

    @property
    def skipped(self) -> bool:
        return self.outcome in SKIPPED_OUTCOMES

    @property
    def failed(self) -> bool:
        return self.outcome == OUTCOME_ERROR


class _SkipSettlement(Exception):
    """内部流程控制：锁内复核不通过时跳出并 rollback。"""

    def __init__(self, outcome: str, detail: str):
        super().__init__(detail)
        self.outcome = outcome
        self.detail = detail


def no_show_deadline(start_at: datetime) -> datetime:
    """签到截止 = 预约开始 + 20 分钟（该时刻仍允许签到）。"""
    return start_at + timedelta(minutes=NO_SHOW_GRACE_MINUTES)


def is_past_checkin_deadline(start_at: datetime, now: datetime) -> bool:
    """严格超过签到截止才可作为 NO_SHOW 候选。"""
    return now > no_show_deadline(start_at)


def _probe_booking(db: Session, booking_id: int):
    """无锁读取 venue_id / user_id，**仅用于确定锁顺序**，不作为业务判定依据。

    独立成函数，便于并发测试在「worker 已选中候选、尚未加锁」的窗口注入签到。
    """
    return (
        db.query(Booking.venue_id, Booking.user_id)
        .filter(Booking.id == booking_id)
        .first()
    )


def _write_no_show_audit(db: Session, *, booking: Booking, detail: dict) -> None:
    """追加一条成功爽约审计事件（与业务变更同事务）。"""
    db.add(
        AuditLog(
            operator_id=None,  # 系统自动结算，无人工操作者
            action=AUDIT_ACTION_NO_SHOW,
            target_type="booking",
            target_id=booking.id,
            detail=json.dumps(detail, ensure_ascii=False, sort_keys=True),
        )
    )


def _has_active_suspension(account: CreditAccount, now: datetime) -> bool:
    return account.suspended_until is not None and account.suspended_until > now


def settle_no_show(
    db: Session,
    booking_id: int,
    *,
    now: datetime | None = None,
) -> NoShowResult:
    """结算单条爽约预约；调用方必须为本次结算提供独立 Session。

    ``now`` 可控时钟仅用于测试 / 运维补跑；生产路径一律 ``now_shanghai()``，
    绝不读取客户端时间。函数本身不抛业务异常：任何失败都 rollback 并返回
    ``OUTCOME_ERROR``，保证 worker 单条失败不阻断其他预约。
    """
    current = now or now_shanghai()
    probe = _probe_booking(db, booking_id)
    if probe is None:
        return NoShowResult(booking_id, OUTCOME_SKIPPED_NOT_FOUND, "预约不存在")

    try:
        # ---- 锁序：Venue -> User -> Booking -> CreditAccount ----
        _lock_venue(db, probe.venue_id)
        _lock_user_row(db, probe.user_id)
        booking = _lock_booking(db, booking_id)
        if booking is None:
            raise _SkipSettlement(OUTCOME_SKIPPED_NOT_FOUND, "预约已不存在")

        # ---- 锁内当前读复核（不依赖任何旧快照）----
        if booking.status == BOOKING_STATUS_CHECKED_IN:
            if booking.check_in_at is None:
                logger.error(
                    "no_show anomaly: booking_id=%s status=CHECKED_IN but check_in_at IS NULL; skip",
                    booking_id,
                )
                raise _SkipSettlement(OUTCOME_SKIPPED_INCONSISTENT, "CHECKED_IN 但缺少签到时间")
            raise _SkipSettlement(OUTCOME_SKIPPED_CHECKED_IN, "已签到，绝不自动爽约")

        if booking.status != BOOKING_STATUS_PENDING_CHECKIN:
            if booking.status == BOOKING_STATUS_NO_SHOW:
                # 已是 NO_SHOW 且有结算记录 → 幂等跳过；没有结算记录则是数据异常，只告警不扣分。
                already = (
                    db.query(NoShowSettlement.id)
                    .filter(NoShowSettlement.booking_id == booking_id)
                    .first()
                )
                if already is not None:
                    raise _SkipSettlement(OUTCOME_SKIPPED_ALREADY_SETTLED, "已完成爽约结算")
                logger.error(
                    "no_show anomaly: booking_id=%s is NO_SHOW but has no settlement; skip",
                    booking_id,
                )
            if booking.check_in_at is not None and booking.status != BOOKING_STATUS_COMPLETED:
                logger.error(
                    "no_show anomaly: booking_id=%s status=%s has check_in_at; skip",
                    booking_id, booking.status,
                )
            raise _SkipSettlement(OUTCOME_SKIPPED_STATE, f"状态 {booking.status} 不允许爽约结算")

        if booking.check_in_at is not None:
            logger.error(
                "no_show anomaly: booking_id=%s PENDING_CHECKIN but check_in_at is set; skip",
                booking_id,
            )
            raise _SkipSettlement(OUTCOME_SKIPPED_INCONSISTENT, "PENDING_CHECKIN 但已有签到时间")

        has_checkin_row = (
            db.query(BookingCheckin.id)
            .filter(BookingCheckin.booking_id == booking_id)
            .first()
            is not None
        )
        if has_checkin_row:
            logger.error(
                "no_show anomaly: booking_id=%s has booking_checkins row but no check_in_at; skip",
                booking_id,
            )
            raise _SkipSettlement(OUTCOME_SKIPPED_INCONSISTENT, "存在签到记录但预约未标记签到")

        # 时间边界：开始前 / +19min / 恰好 +20min 一律不判 NO_SHOW。
        if not is_past_checkin_deadline(booking.start_at, current):
            raise _SkipSettlement(
                OUTCOME_SKIPPED_TOO_EARLY,
                f"仍在签到窗口内（截止 {format_shanghai(no_show_deadline(booking.start_at))}）",
            )

        # ---- 第 4 把锁：信用账户 ----
        account = _lock_credit_account(db, booking.user_id)
        if account is None:
            raise RuntimeError("credit account missing")

        # ---- 幂等：是否已完成过爽约结算 / 已有 NO_SHOW 流水 ----
        existing = (
            db.query(NoShowSettlement.id)
            .filter(NoShowSettlement.booking_id == booking_id)
            .first()
        )
        if existing is not None:
            raise _SkipSettlement(OUTCOME_SKIPPED_ALREADY_SETTLED, "已有爽约结算记录")
        existing_record = (
            db.query(CreditRecord.id)
            .filter(
                CreditRecord.related_booking_id == booking_id,
                CreditRecord.type == CREDIT_TYPE_NO_SHOW,
            )
            .first()
        )
        if existing_record is not None:
            logger.error(
                "no_show anomaly: booking_id=%s has NO_SHOW credit record but no settlement; skip",
                booking_id,
            )
            raise _SkipSettlement(OUTCOME_SKIPPED_INCONSISTENT, "存在爽约流水但无结算记录")

        # ---- 业务变更（同一事务）----
        before_score = int(account.score)
        # 实际扣分 = min(20, 当前积分)，下限 0；CreditRecord 记实际变更值。
        deducted = min(NO_SHOW_DEDUCTION, max(CREDIT_SCORE_MIN, before_score))
        after_score = max(CREDIT_SCORE_MIN, before_score - deducted)

        account.score = after_score
        suspension_applied = False
        suspended_until_value: str | None = None
        if after_score <= SUSPENSION_THRESHOLD and not _has_active_suspension(account, current):
            account.suspended_until = current + timedelta(days=SUSPENSION_DAYS)
            suspension_applied = True
            suspended_until_value = format_shanghai(account.suspended_until)

        booking.status = BOOKING_STATUS_NO_SHOW
        booking.credit_deduction = -deducted

        db.add(
            CreditRecord(
                user_id=booking.user_id,
                type=CREDIT_TYPE_NO_SHOW,
                change=-deducted,
                balance_after=after_score,
                # 模型无 balance_before 列：把变更前余额写进 reason 与审计详情，
                # 不新建平行积分系统、不改表结构。
                reason=f"爽约自动结算（{before_score}→{after_score}，实际扣 {deducted} 分）",
                related_booking_id=booking.id,
            )
        )
        db.add(
            NoShowSettlement(
                booking_id=booking.id,
                user_id=booking.user_id,
                deducted_score=-deducted,
                suspension_applied=suspension_applied,
                settled_at=current,
            )
        )
        _write_no_show_audit(
            db,
            booking=booking,
            detail={
                "source": "no_show_worker",
                "booking_no": booking.booking_no,
                "credit_type": CREDIT_TYPE_NO_SHOW,
                "balance_before": before_score,
                "balance_after": after_score,
                "change": -deducted,
                "suspension_applied": suspension_applied,
                "suspended_until": suspended_until_value,
                "settled_at": format_shanghai(current),
            },
        )

        db.commit()
        logger.info(
            "no_show settled: booking_id=%s user_id=%s score=%s->%s deducted=%s suspension=%s",
            booking_id, booking.user_id, before_score, after_score, deducted, suspension_applied,
        )
        return NoShowResult(
            booking_id=booking_id,
            outcome=OUTCOME_SETTLED,
            detail="爽约结算完成",
            before_score=before_score,
            after_score=after_score,
            deducted=deducted,
            suspension_applied=suspension_applied,
        )

    except _SkipSettlement as skip:
        db.rollback()
        return NoShowResult(booking_id, skip.outcome, skip.detail)
    except IntegrityError:
        db.rollback()
        # 两个事务并发插入 NoShowSettlement 时，唯一约束兜底；确认后按幂等跳过。
        try:
            exists = (
                db.query(NoShowSettlement.id)
                .filter(NoShowSettlement.booking_id == booking_id)
                .first()
            )
        except Exception:  # noqa: BLE001 - 只用于判定，失败按 ERROR 处理
            exists = None
        if exists is not None:
            return NoShowResult(
                booking_id, OUTCOME_SKIPPED_ALREADY_SETTLED, "并发结算已由另一 worker 完成"
            )
        logger.error("no_show integrity error: booking_id=%s", booking_id)
        return NoShowResult(booking_id, OUTCOME_ERROR, "唯一约束冲突，已回滚")
    except Exception as exc:  # noqa: BLE001 - 单条失败不阻断其他预约
        db.rollback()
        logger.error(
            "no_show settlement failed: booking_id=%s error_type=%s",
            booking_id, type(exc).__name__,
        )
        return NoShowResult(booking_id, OUTCOME_ERROR, type(exc).__name__)
