"""场地特殊预约条件模型。

阶段三 S3-5：每场地可配置多项特殊预约条件，按 rule_type 区分。
四种规则类型常量定义见 app.core.special_rules（供模型、Schema、业务层复用）。
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class VenueSpecialRule(Base):
    """场地特殊预约条件（一条记录对应一种规则类型）。"""

    __tablename__ = "venue_special_rules"
    __table_args__ = (
        UniqueConstraint("venue_id", "rule_type", name="uq_venue_special_rule_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True, comment="对应场地 ID"
    )
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="规则类型")
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1"), comment="是否启用"
    )
    # 结构化配置（类型对应的固定结构，见 app.core.special_rules）。
    config: Mapped[dict] = mapped_column(JSON, nullable=False, comment="结构化配置")

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )

    venue: Mapped["Venue"] = relationship(back_populates="special_rules")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<VenueSpecialRule id={self.id} venue_id={self.venue_id} type={self.rule_type}>"
