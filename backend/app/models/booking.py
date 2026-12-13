"""预约模型：预约记录与签到记录。

预约状态（七种正式状态，与 API 契约、需求说明书一致）：
PENDING_APPROVAL / PENDING_CHECKIN / CHECKED_IN /
COMPLETED / CANCELLED / NO_SHOW / REJECTED。
禁止新增 EXPIRED，禁止审批超时规则。
"""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.booking_status import BOOKING_STATUSES


class Booking(Base):
    """预约记录。"""

    __tablename__ = "bookings"
    __table_args__ = (
        # 场地 + 时间段的冲突检测辅助索引（业务层仍需事务/锁兜底并发）。
        Index("ix_bookings_venue_time", "venue_id", "start_at", "end_at"),
        Index("ix_bookings_user_status", "user_id", "status"),
        # 状态合法值约束：仅允许七种正式状态。
        CheckConstraint(
            "status IN ('PENDING_APPROVAL','PENDING_CHECKIN','CHECKED_IN',"
            "'COMPLETED','CANCELLED','NO_SHOW','REJECTED')",
            name="ck_bookings_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    booking_no: Mapped[str] = mapped_column(
        String(32), nullable=False, unique=True, index=True, comment="预约编号（业务唯一）"
    )
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="RESTRICT"), nullable=False, index=True, comment="场地 ID"
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True, comment="预约人 ID"
    )
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="预约开始时间")
    end_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="预约结束时间")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True,
        comment="七种状态之一（见 booking_status 常量），创建时由业务层显式传入",
    )
    check_in_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="实际签到时间")
    actual_end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="实际结束时间")
    credit_deduction: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="本次取消/爽约扣分（无扣分为 NULL 或 0）"
    )
    # 审批相关：审批人、时间、意见（仅 PENDING_APPROVAL 流程使用）。
    approved_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, comment="审批人 ID"
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="审批时间")
    approve_comment: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="审批意见")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )

    # ---- S4-2-1（0004）：阶段四特殊预约入参与规则快照，全部可空 ----
    expected_participants: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="预计参与人数"
    )
    activity_type: Mapped[str | None] = mapped_column(
        String(32), nullable=True, comment="活动类型"
    )
    has_external_participants: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True, comment="是否有校外人员"
    )
    requested_equipment: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True, comment="本次申请的特殊设备类型数组"
    )
    matched_rules: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="服务端生成的命中规则快照（客户端禁止提交）"
    )

    venue: Mapped["Venue"] = relationship()
    # Booking -> User 存在两条外键路径（user_id 与 approved_by），
    # 必须显式指定 foreign_keys，否则 SQLAlchemy 无法判定关联（映射器配置失败）。
    user: Mapped["User"] = relationship(foreign_keys="Booking.user_id")
    approver: Mapped["User | None"] = relationship(foreign_keys="Booking.approved_by")
    checkin: Mapped["BookingCheckin | None"] = relationship(
        back_populates="booking", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Booking id={self.id} no={self.booking_no} status={self.status}>"


class BookingCheckin(Base):
    """签到记录（与预约一对一）。"""

    __tablename__ = "booking_checkins"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, unique=True, index=True, comment="预约 ID"
    )
    # 扫码得到的二维码标识（用于校验与场地匹配）。
    qr_token: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="二维码标识")
    check_in_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="签到时间")
    # 签到照片对象 key（私有存储，仅保存 key 不保存二进制；签到后可补传）。
    photo_key: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="签到照片对象 key（私有存储）"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="记录创建时间"
    )

    booking: Mapped["Booking"] = relationship(back_populates="checkin")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<BookingCheckin booking_id={self.booking_id} at={self.check_in_at}>"
