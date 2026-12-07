"""信用分模型：账户 + 变动流水。

积分规则（业务规则卡第 6 项，不得擅自修改）：
- 初始 100 分；范围 0~100。
- 正常完成 / 提前结束 +5；开始前 ≥30 分钟取消 0；<30 分钟取消 -5；爽约 -20。
- 余额与流水必须一致（NFR-A03）。

变动类型枚举：COMPLETE(+5) / CANCEL_LATE(-5) / NO_SHOW(-20) / APPEAL_REFUND(返还)。
"""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CreditAccount(Base):
    """用户信用分账户（与用户一对一）。"""

    __tablename__ = "credit_accounts"
    __table_args__ = (
        # 信用分范围约束：0~100（业务规则卡第 6 项）。
        CheckConstraint("score >= 0 AND score <= 100", name="ck_credit_accounts_score_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True, comment="用户 ID"
    )
    score: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, comment="当前信用分（0-100）"
    )
    # 停权到期时间；NULL 表示未停权。停权规则：≤50 分且未停权则停权 7 天。
    suspended_until: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="停权到期时间，NULL=未停权"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )

    user: Mapped["User"] = relationship(back_populates="credit_account")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CreditAccount user_id={self.user_id} score={self.score}>"


class CreditRecord(Base):
    """信用分变动流水（不可变，只追加）。"""

    __tablename__ = "credit_records"
    __table_args__ = (
        # 变动类型合法值约束。
        CheckConstraint(
            "type IN ('COMPLETE','CANCEL_LATE','NO_SHOW','APPEAL_REFUND')",
            name="ck_credit_records_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True, comment="用户 ID"
    )
    # 变动类型：COMPLETE / CANCEL_LATE / NO_SHOW / APPEAL_REFUND。
    type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="变动类型")
    change: Mapped[int] = mapped_column(Integer, nullable=False, comment="变动分值（可正可负）")
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False, comment="变动后余额")
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="原因")
    related_booking_id: Mapped[int | None] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True, index=True, comment="关联预约 ID"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )

    user: Mapped["User"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CreditRecord user_id={self.user_id} type={self.type} change={self.change}>"
