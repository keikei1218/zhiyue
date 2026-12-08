"""操作审计日志模型。

记录管理端关键操作（审批、角色调整、停权、申诉审核、场地管理等），
用于「操作日志」接口与可追溯性（NFR）。
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class AuditLog(Base):
    """操作审计日志（只追加，不可变）。"""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # 操作者；可为空（如系统自动操作）。
    operator_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True, comment="操作者 ID"
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="操作类型")
    target_type: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="操作对象类型")
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="操作对象 ID")
    detail: Mapped[str | None] = mapped_column(Text, nullable=True, comment="操作详情（JSON 文本）")
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="来源 IP")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), index=True, comment="操作时间"
    )

    operator: Mapped["User | None"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AuditLog id={self.id} action={self.action}>"
