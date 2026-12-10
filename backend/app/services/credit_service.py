"""统一信用服务（S6-1）。

职责：把「积分变动 + 停权判断 + 余额/流水一致」集中为唯一入口，
供预约（取消/完成）、NO_SHOW 结算、申诉返还等业务复用，避免多处重复实现
导致余额与流水漂移。

设计约束（业务规则卡 V1.1 > 需求说明书 V1.2）：
- 初始 100 分；上限 100；下限 0。
- 任何积分变动必须同时写 CreditAccount.score 与 CreditRecord，
  且 balance_after 与实际余额一致（NFR-A03）。
- 不允许负数余额；不允许只改余额不写流水。
- 停权规则：NO_SHOW 扣分后余额 <=50 且当前无有效停权时，触发 7 天停权；
  停权截止由服务端统一北京时间计算，客户端不得传入。
- 信用变动类型严格对齐 credit.py 的 CheckConstraint：
  COMPLETE(+5) / CANCEL_LATE(-5) / NO_SHOW(-20) / APPEAL_REFUND(返还)。

本模块只做「无锁的纯计算 + 提供带锁的原子变更原语」；调用方负责按
Venue -> User -> Booking -> CreditAccount 锁序持有锁后调用。
不在此处新建第二套积分体系，复用 CreditAccount / CreditRecord。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.time_utils import now_shanghai
from app.models.credit import CreditAccount, CreditRecord

# ---- 业务参数（与业务规则卡 V1.1 严格一致）----
CREDIT_SCORE_INITIAL = 100
CREDIT_SCORE_MIN = 0
CREDIT_SCORE_MAX = 100

# 信用变动类型（与 credit.py CheckConstraint 一致）。
CREDIT_TYPE_COMPLETE = "COMPLETE"        # 正常完成 / 提前结束 +5
CREDIT_TYPE_CANCEL_LATE = "CANCEL_LATE"  # 临近开始取消 -5
CREDIT_TYPE_NO_SHOW = "NO_SHOW"          # 爽约 -20（实际扣分最多 20）
CREDIT_TYPE_APPEAL_REFUND = "APPEAL_REFUND"  # 申诉通过返还

# NO_SHOW 扣分与停权阈值（与 no_show_service 保持一致，单一事实来源）。
NO_SHOW_DEDUCTION = 20
SUSPENSION_THRESHOLD = 50
SUSPENSION_DAYS = 7


def clamp_score(score: int) -> int:
    """把积分夹取到 [0, 100]。"""
    return max(CREDIT_SCORE_MIN, min(CREDIT_SCORE_MAX, score))


def actual_no_show_deduction(current_score: int) -> int:
    """NO_SHOW 实际扣分 = min(20, 当前余额)，下限 0。"""
    return min(NO_SHOW_DEDUCTION, max(CREDIT_SCORE_MIN, current_score))


def is_suspension_active(account: CreditAccount, now: datetime | None = None) -> bool:
    """当前是否处于有效停权期：suspended_until 存在且严格晚于 now。

    到期（now >= suspended_until）即视为已恢复，不视为停权。
    """
    current = now or now_shanghai()
    return account.suspended_until is not None and account.suspended_until > current


def suspension_due(now: datetime | None = None) -> datetime:
    """计算停权截止时间 = 当前 + 7 天（服务端统一北京时间）。"""
    return (now or now_shanghai()) + timedelta(days=SUSPENSION_DAYS)


def should_trigger_suspension(after_score: int, account: CreditAccount, now: datetime | None = None) -> bool:
    """NO_SHOW 扣分后是否应触发停权：余额 <=50 且当前无有效停权。"""
    return after_score <= SUSPENSION_THRESHOLD and not is_suspension_active(account, now)


def apply_credit_change(
    db: Session,
    *,
    user_id: int,
    change: int,
    credit_type: str,
    reason: str,
    related_booking_id: int | None = None,
) -> tuple[int, int]:
    """原子变更信用余额并追加流水，返回 (actual_change, new_score)。

    调用方必须已持有 CreditAccount 行锁（锁序第 4 位）。余额夹取到 [0,100]，
    actual_change 为真实变更量（受上下限影响可能与传入 change 不同），
    CreditRecord 记实际变更值，保证余额与流水一致。
    """
    from sqlalchemy import select

    account = db.scalars(
        select(CreditAccount).where(CreditAccount.user_id == user_id)
    ).first()
    if account is None:
        raise RuntimeError(f"credit account missing for user_id={user_id}")

    before = int(account.score)
    new_score = clamp_score(before + change)
    actual_change = new_score - before

    account.score = new_score
    db.add(
        CreditRecord(
            user_id=user_id,
            type=credit_type,
            change=actual_change,
            balance_after=new_score,
            reason=reason,
            related_booking_id=related_booking_id,
        )
    )
    return actual_change, new_score


def ensure_credit_account(db: Session, user_id: int) -> CreditAccount:
    """确保用户信用账户存在（初始 100 分），不存在则创建（用于注册/补全）。"""
    from sqlalchemy import select

    account = db.scalars(
        select(CreditAccount).where(CreditAccount.user_id == user_id)
    ).first()
    if account is None:
        account = CreditAccount(user_id=user_id, score=CREDIT_SCORE_INITIAL, suspended_until=None)
        db.add(account)
        db.flush()
    return account


def get_credit_summary(db: Session, user_id: int) -> dict:
    """查询学生信用概览：当前分、停权状态、NO_SHOW 次数。

    只读，不锁行。停权状态按「now < suspended_until」实时判定，
    到期即视为已恢复，不返回过期的停权时间。
    """
    from sqlalchemy import select

    from app.models.booking import Booking

    account = db.scalars(
        select(CreditAccount).where(CreditAccount.user_id == user_id)
    ).first()
    now = now_shanghai()
    score = int(account.score) if account is not None else CREDIT_SCORE_INITIAL

    suspended = is_suspension_active(account, now) if account is not None else False
    suspended_until = None
    if suspended and account is not None and account.suspended_until is not None:
        suspended_until = account.suspended_until

    no_show_count = (
        db.query(Booking.id)
        .filter(Booking.user_id == user_id, Booking.status == "NO_SHOW")
        .count()
    )

    return {
        "score": score,
        "suspended": suspended,
        "suspended_until": suspended_until,
        "no_show_count": no_show_count,
    }


def list_credit_records(db: Session, user_id: int, page: int, page_size: int) -> tuple[list[CreditRecord], int]:
    """查询学生积分流水（分页，按时间倒序）。"""
    q = db.query(CreditRecord).filter(CreditRecord.user_id == user_id)
    total = q.count()
    rows = q.order_by(CreditRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return rows, total
