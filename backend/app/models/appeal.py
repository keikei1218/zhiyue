"""申诉模型：申诉记录 + 附件。

申诉状态：PENDING（待审核）/ APPROVED（通过）/ REJECTED（驳回）。
申诉须在爽约发生后 3 天内提交（TC-25）。
附件表仅记录元数据，真实文件存储由后续阶段接入对象存储（第一阶段不实现）。
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Appeal(Base):
    """爽约申诉记录。"""

    __tablename__ = "appeals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, unique=True, index=True,
        comment="关联爽约预约 ID（一次爽约一条申诉）",
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True, comment="申诉人 ID"
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False, comment="申诉理由")
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="PENDING", index=True, comment="PENDING/APPROVED/REJECTED"
    )
    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, comment="审核人 ID"
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="审核时间")
    review_comment: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="审核意见")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="提交时间"
    )

    attachments: Mapped[list["AppealAttachment"]] = relationship(
        back_populates="appeal", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Appeal booking_id={self.booking_id} status={self.status}>"


class AppealAttachment(Base):
    """申诉附件元数据（真实文件存储后续阶段接入）。"""

    __tablename__ = "appeal_attachments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    appeal_id: Mapped[int] = mapped_column(
        ForeignKey("appeals.id", ondelete="CASCADE"), nullable=False, index=True, comment="申诉 ID"
    )
    # 文件名（原始名，用于展示）。
    file_name: Mapped[str] = mapped_column(String(255), nullable=False, comment="文件名")
    # 对象存储 key 或路径（后续接入真实存储后填写）。
    file_key: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="存储 key/路径")
    file_type: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="MIME 类型")
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="文件大小（字节）")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="上传时间"
    )

    appeal: Mapped["Appeal"] = relationship(back_populates="attachments")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AppealAttachment id={self.id} file={self.file_name}>"
