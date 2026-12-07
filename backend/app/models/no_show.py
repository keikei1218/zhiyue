"""爽约结算模型。

爽约结算必须幂等：同一预约只能结算一次（TC-32/TC-33），
通过 booking_id 唯一约束保证，避免重复扣分。
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class NoShowSettlement(Base):
    """爽约结算记录（幂等）。"""

    __tablename__ = "no_show_settlements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, unique=True, index=True,
        comment="预约 ID（唯一，保证幂等）",
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True, comment="用户 ID"
    )
    deducted_score: Mapped[int] = mapped_column(Integer, nullable=False, comment="扣分（爽约 -20）")
    # 结算时是否触发停权；用于申诉恢复时反查。
    suspension_applied: Mapped[bool] = mapped_column(default=False, nullable=False, comment="是否触发停权")
    settled_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="结算时间"
    )

    booking: Mapped["Booking"] = relationship()
    user: Mapped["User"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<NoShowSettlement booking_id={self.booking_id} deducted={self.deducted_score}>"
