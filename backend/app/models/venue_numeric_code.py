"""场地数字码签到凭证模型（签到双通道：数字码备用入口）。

设计目标（依据产品需求「数字码签到」备用方式）：
- 数字码是二维码签到之外的**可靠备用签到方式**，与二维码共用同一套
  后端签到状态转换逻辑，不另立一套签到规则；
- 数字码必须绑定具体 venue，与有效期关联，支持：
  - 有效期（``expires_at``，NULL=不过期，仍可被 is_active 撤销）；
  - 错误次数限制（``max_attempts``，NULL=不限；``failed_attempts`` 累计）；
  - 重复使用限制（``used_at`` 非空即已使用，数字码一次性消费，不可重复签到）。

安全约束：
- 数字码只由服务端 / 管理端 / 种子工具签发，绝不硬编码固定万能码，
  也不在前端写死任何正确答案；
- 数字码仅含数字，长度由签发端控制，本表不校验具体位数的业务含义；
- 数据库只存数字码本身（与二维码 token 一致，便于比对与演示），
  如需更高强度（只存摘要）属后续阶段评估，不在本阶段擅自引入。
"""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class VenueNumericCode(Base):
    """场地数字码签到凭证（备用签到方式）。"""

    __tablename__ = "venue_numeric_codes"
    __table_args__ = (
        # 数字码查询：按场地 + 是否有效。
        Index("ix_venue_numeric_venue_active", "venue_id", "is_active"),
        # 按场地 + 有效 + 过期时间（签到验证常用）。
        Index("ix_venue_numeric_lookup", "venue_id", "is_active", "expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="绑定场地 ID",
    )
    # 数字码内容（仅数字，唯一，不可预测；签发端负责随机生成）。
    code: Mapped[str] = mapped_column(
        String(32), nullable=False, unique=True, index=True, comment="数字码（仅数字）"
    )
    # 是否有效（撤销即置 False）。
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="是否有效（撤销即 False）"
    )
    # 过期时间；NULL 表示不过期（仍可被 is_active 撤销）。
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="过期时间，NULL=不过期"
    )
    # 最大错误次数；NULL 表示不限制。超过即拒绝（需管理端重置）。
    max_attempts: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="最大错误次数（NULL=不限）"
    )
    # 已累计错误次数（每次校验失败 +1）。
    failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="已累计错误次数"
    )
    # 已使用时间；非空即已消费（数字码一次性，不可重复签到）。
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="已使用时间（非空=已消费，不可重复）"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )

    venue: Mapped["Venue"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<VenueNumericCode id={self.id} venue_id={self.venue_id} "
            f"active={self.is_active} used={self.used_at is not None}>"
        )
