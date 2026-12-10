"""S6-3：爽约申诉服务（提交、列表、详情、审核通过/驳回）。

业务规则来源：业务规则卡 V1.1 > 需求说明书 V1.2 > 总阶段计划 V3.0。

核心规则：
- 每条 NO_SHOW 记录只允许提交一次申诉（Appeal.booking_id 唯一约束）。
- 申诉必须在爽约结算后 3 天内提交（以 NoShowSettlement.settled_at 为起算点）。
- 仅该 NO_SHOW 对应的本人可提交。
- 管理员审核通过时：返还该次 NO_SHOW 实际扣分（非固定 20），并撤销
  该次爽约关联且仍有效的停权；审核驳回保留原扣分与停权。
- 重复审核 / 重复返还不得产生第二次积分变化（Appeal 状态机 + 唯一约束兜底）。

锁序（与全项目一致，禁止反转）：
    Venue -> User -> Booking -> CreditAccount

本模块只做申诉领域事务；数据范围（场地/学院）校验由 API 层调用 scopes 完成。
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.codes import BUSINESS_CODES, Code
from app.core.responses import ApiError
from app.core.time_utils import format_shanghai, now_shanghai
from app.models.appeal import Appeal
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.models.user import User
from app.services.booking_service import (
    _lock_booking,
    _lock_credit_account,
    _lock_user_row,
    _lock_venue,
)
from app.services.credit_service import (
    CREDIT_SCORE_MAX,
    CREDIT_TYPE_APPEAL_REFUND,
    actual_no_show_deduction,
)

logger = logging.getLogger("app.appeal")

# ---- 业务参数（业务规则卡 V1.1）----
APPEAL_DEADLINE_DAYS = 3        # 爽约结算后 3 天内可申诉
APPEAL_STATUS_PENDING = "PENDING"
APPEAL_STATUS_APPROVED = "APPROVED"
APPEAL_STATUS_REJECTED = "REJECTED"

# 审计动作。
AUDIT_ACTION_APPEAL_SUBMIT = "appeal_submit"
AUDIT_ACTION_APPEAL_APPROVE = "appeal_approve"
AUDIT_ACTION_APPEAL_REJECT = "appeal_reject"


@dataclass(frozen=True)
class AppealView:
    """申诉视图数据（列表 / 详情统一结构，供 API 层序列化）。"""

    id: int
    booking_id: int
    booking_no: str
    user_id: int
    reason: str
    status: str
    no_show_deducted: int
    no_show_at: str | None
    reviewed_by: int | None
    reviewed_at: str | None
    review_comment: str | None
    refunded_score: int
    created_at: str


def _appeal_not_allowed(msg: str) -> ApiError:
    return ApiError(BUSINESS_CODES["APPEAL_NOT_ALLOWED"], msg, http_status=400)


def _appeal_expired(msg: str) -> ApiError:
    return ApiError(BUSINESS_CODES["APPEAL_EXPIRED"], msg, http_status=400)


def _appeal_exists(msg: str) -> ApiError:
    return ApiError(BUSINESS_CODES["APPEAL_ALREADY_EXISTS"], msg, http_status=400)


def _appeal_state(msg: str) -> ApiError:
    return ApiError(BUSINESS_CODES["APPEAL_STATE_INVALID"], msg, http_status=400)


def _lock_settlement(db: Session, booking_id: int) -> NoShowSettlement | None:
    """加锁读取某预约的爽约结算记录（锁序第 3 位后）。"""
    stmt = (
        select(NoShowSettlement)
        .where(NoShowSettlement.booking_id == booking_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return db.scalars(stmt).first()


def _settlement_deducted(settlement: NoShowSettlement) -> int:
    """NO_SHOW 实际扣分（模型存负值，取绝对值）。"""
    return abs(int(settlement.deducted_score))


def _build_view(
    db: Session,
    appeal: Appeal,
    *,
    booking: Booking | None = None,
    settlement: NoShowSettlement | None = None,
) -> AppealView:
    """组装申诉视图（含关联预约/爽约结算信息）。"""
    if booking is None:
        booking = db.get(Booking, appeal.booking_id)
    if settlement is None:
        settlement = (
            db.query(NoShowSettlement)
            .filter(NoShowSettlement.booking_id == appeal.booking_id)
            .first()
        )

    deducted = _settlement_deducted(settlement) if settlement is not None else 0
    refunded = deducted if appeal.status == APPEAL_STATUS_APPROVED else 0

    return AppealView(
        id=appeal.id,
        booking_id=appeal.booking_id,
        booking_no=booking.booking_no if booking is not None else "",
        user_id=appeal.user_id,
        reason=appeal.reason,
        status=appeal.status,
        no_show_deducted=deducted,
        no_show_at=format_shanghai(settlement.settled_at) if settlement is not None and settlement.settled_at else None,
        reviewed_by=appeal.reviewed_by,
        reviewed_at=format_shanghai(appeal.reviewed_at) if appeal.reviewed_at else None,
        review_comment=appeal.review_comment,
        refunded_score=refunded,
        created_at=format_shanghai(appeal.created_at) if appeal.created_at else None,
    )


def submit_appeal(db: Session, *, user: User, booking_id: int, reason: str) -> AppealView:
    """学生提交申诉（3 天期限 + 本人 + 唯一 + 已结算校验）。

    - 仅该 NO_SHOW 对应的本人可提交（越权统一 404 不泄露存在性）；
    - 预约必须是 NO_SHOW 且存在结算记录；
    - 距结算时间超过 3 天拒绝；
    - 已存在申诉（任意状态）拒绝。
    """
    now = now_shanghai()
    if not reason or not reason.strip():
        raise ApiError(Code.BAD_REQUEST, "申诉理由不能为空", http_status=400)
    reason = reason.strip()

    # 无锁定位 venue_id / user_id（仅用于锁序与本人判定）。
    probe = (
        db.query(Booking.venue_id, Booking.user_id, Booking.status, Booking.booking_no)
        .filter(Booking.id == booking_id)
        .first()
    )
    if probe is None or probe.user_id != user.id:
        raise ApiError(Code.NOT_FOUND, "爽约记录不存在", http_status=404)

    try:
        _lock_venue(db, probe.venue_id)
        _lock_user_row(db, user.id)
        booking = _lock_booking(db, booking_id)
        if booking is None or booking.user_id != user.id:
            raise ApiError(Code.NOT_FOUND, "爽约记录不存在", http_status=404)

        # 必须是 NO_SHOW 状态。
        if booking.status != "NO_SHOW":
            raise _appeal_not_allowed("当前记录非爽约，不允许申诉")

        settlement = _lock_settlement(db, booking_id)
        if settlement is None:
            raise _appeal_not_allowed("该爽约尚未结算，无法申诉")

        # 3 天期限（以结算时间为起算点）。
        deadline = settlement.settled_at + timedelta(days=APPEAL_DEADLINE_DAYS)
        if now > deadline:
            raise _appeal_expired("已超过 3 天申诉期限，无法申诉")

        # 唯一性：一条爽约一条申诉（Appeal.booking_id 唯一约束兜底）。
        existing = db.query(Appeal.id).filter(Appeal.booking_id == booking_id).first()
        if existing is not None:
            raise _appeal_exists("该爽约已提交过申诉")

        appeal = Appeal(booking_id=booking_id, user_id=user.id, reason=reason, status=APPEAL_STATUS_PENDING)
        db.add(appeal)
        db.flush()

        db.add(
            AuditLog(
                operator_id=user.id,
                action=AUDIT_ACTION_APPEAL_SUBMIT,
                target_type="appeal",
                target_id=appeal.id,
                detail=json.dumps(
                    {"booking_id": booking_id, "booking_no": booking.booking_no},
                    ensure_ascii=False,
                ),
            )
        )

        db.commit()
        logger.info("appeal submitted: id=%s booking_id=%s user=%s", appeal.id, booking_id, user.id)
        return _build_view(db, appeal, booking=booking, settlement=settlement)

    except ApiError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise _appeal_exists("该爽约已提交过申诉") from None
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("appeal submit failed: booking_id=%s", booking_id)
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from exc


def list_my_appeals(db: Session, *, user_id: int, page: int, page_size: int) -> tuple[list[AppealView], int]:
    """学生本人申诉列表（分页，稳定排序）。"""
    q = db.query(Appeal).filter(Appeal.user_id == user_id)
    total = q.count()
    rows = (
        q.order_by(Appeal.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    views = [_build_view(db, a) for a in rows]
    return views, total


def get_my_appeal(db: Session, *, user_id: int, appeal_id: int) -> AppealView:
    """学生本人申诉详情（越权统一 404）。"""
    appeal = db.get(Appeal, appeal_id)
    if appeal is None or appeal.user_id != user_id:
        raise ApiError(Code.NOT_FOUND, "申诉不存在", http_status=404)
    return _build_view(db, appeal)


def list_pending_appeals(db: Session, *, page: int, page_size: int) -> tuple[list[AppealView], int]:
    """管理员待审核申诉列表（PENDING，稳定排序）。"""
    q = db.query(Appeal).filter(Appeal.status == APPEAL_STATUS_PENDING)
    total = q.count()
    rows = q.order_by(Appeal.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    views = [_build_view(db, a) for a in rows]
    return views, total


def list_all_appeals(
    db: Session, *, status: str | None, page: int, page_size: int
) -> tuple[list[AppealView], int]:
    """管理员全部申诉列表（可按状态筛选）。"""
    q = db.query(Appeal)
    if status is not None:
        q = q.filter(Appeal.status == status)
    total = q.count()
    rows = q.order_by(Appeal.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    views = [_build_view(db, a) for a in rows]
    return views, total


def get_appeal_detail(db: Session, *, appeal_id: int) -> AppealView:
    """管理员申诉详情（含关联预约/结算/当前信用与停权，由 API 层补充）。"""
    appeal = db.get(Appeal, appeal_id)
    if appeal is None:
        raise ApiError(Code.NOT_FOUND, "申诉不存在", http_status=404)
    return _build_view(db, appeal)


def approve_appeal(db: Session, *, admin: User, appeal_id: int, comment: str | None) -> AppealView:
    """审核通过（完整事务：返还实际扣分 + 撤销关联停权 + 审计 + 防重复）。

    - 仅 PENDING 可审核；
    - 返还 = 该次 NO_SHOW 实际扣分（绝对值），受 0-100 上限约束；
    - 撤销该次爽约关联且仍有效的停权；
    - 重复审核 / 重复返还不产生第二次积分变化。
    """
    now = now_shanghai()

    appeal = db.query(Appeal).filter(Appeal.id == appeal_id).with_for_update().first()
    if appeal is None:
        raise ApiError(Code.NOT_FOUND, "申诉不存在", http_status=404)

    if appeal.status != APPEAL_STATUS_PENDING:
        raise _appeal_state("申诉已审核，不能重复处理")

    booking = db.get(Booking, appeal.booking_id)
    if booking is None:
        raise ApiError(Code.NOT_FOUND, "关联预约不存在", http_status=404)

    try:
        _lock_venue(db, booking.venue_id)
        _lock_user_row(db, appeal.user_id)
        _lock_booking(db, appeal.booking_id)

        settlement = _lock_settlement(db, appeal.booking_id)
        if settlement is None:
            raise _appeal_not_allowed("该爽约缺少结算记录，无法返还")

        account = _lock_credit_account(db, appeal.user_id)
        if account is None:
            raise ApiError(Code.INTERNAL_ERROR, "信用账户不存在", http_status=500)

        # 实际扣分（绝对值）。
        deducted = _settlement_deducted(settlement)

        # 返还：受 0-100 上限约束，不允许超过上限造成流水与余额不一致。
        before = int(account.score)
        refund = min(deducted, CREDIT_SCORE_MAX - before)
        if refund < 0:
            refund = 0
        after = before + refund
        account.score = after

        # 撤销该次爽约关联且仍有效的停权。
        suspension_revoked = False
        if account.suspended_until is not None and account.suspended_until > now:
            account.suspended_until = None
            suspension_revoked = True

        if refund > 0:
            db.add(
                CreditRecord(
                    user_id=appeal.user_id,
                    type=CREDIT_TYPE_APPEAL_REFUND,
                    change=refund,
                    balance_after=after,
                    reason=f"申诉通过，返还爽约扣分 {deducted} 分（实际返还 {refund} 分）",
                    related_booking_id=appeal.booking_id,
                )
            )

        appeal.status = APPEAL_STATUS_APPROVED
        appeal.reviewed_by = admin.id
        appeal.reviewed_at = now
        appeal.review_comment = comment

        db.add(
            AuditLog(
                operator_id=admin.id,
                action=AUDIT_ACTION_APPEAL_APPROVE,
                target_type="appeal",
                target_id=appeal.id,
                detail=json.dumps(
                    {
                        "booking_id": appeal.booking_id,
                        "refunded_score": refund,
                        "deducted_score": deducted,
                        "suspension_revoked": suspension_revoked,
                    },
                    ensure_ascii=False,
                ),
            )
        )

        db.commit()
        logger.info(
            "appeal approved: id=%s refund=%s suspension_revoked=%s",
            appeal.id, refund, suspension_revoked,
        )
        return _build_view(db, appeal, booking=booking, settlement=settlement)

    except ApiError:
        db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("appeal approve failed: id=%s", appeal_id)
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from exc


def reject_appeal(db: Session, *, admin: User, appeal_id: int, comment: str | None) -> AppealView:
    """审核驳回：保留原扣分与停权，不增加积分，写审计。"""
    now = now_shanghai()

    appeal = db.query(Appeal).filter(Appeal.id == appeal_id).with_for_update().first()
    if appeal is None:
        raise ApiError(Code.NOT_FOUND, "申诉不存在", http_status=404)

    if appeal.status != APPEAL_STATUS_PENDING:
        raise _appeal_state("申诉已审核，不能重复处理")

    try:
        appeal.status = APPEAL_STATUS_REJECTED
        appeal.reviewed_by = admin.id
        appeal.reviewed_at = now
        appeal.review_comment = comment

        db.add(
            AuditLog(
                operator_id=admin.id,
                action=AUDIT_ACTION_APPEAL_REJECT,
                target_type="appeal",
                target_id=appeal.id,
                detail=json.dumps({"booking_id": appeal.booking_id}, ensure_ascii=False),
            )
        )

        db.commit()
        logger.info("appeal rejected: id=%s", appeal.id)
        return _build_view(db, appeal)

    except ApiError:
        db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("appeal reject failed: id=%s", appeal_id)
        raise ApiError(Code.INTERNAL_ERROR, "服务繁忙，请稍后重试", http_status=500) from exc
