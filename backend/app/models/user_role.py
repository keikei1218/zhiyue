"""用户角色关联模型。

承载用户与角色的多对多关系，并为「场地管理员」记录其被授权的场地范围。
- STUDENT：无需场地范围。
- VENUE_ADMIN：venue_id 指定其管理的单一场地（一个账号可有多条，管理多场地）。
- COLLEGE_ADMIN：按学院范围管理（范围由 users.college_id 隐含），无需 venue_id。
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class UserRole(Base):
    """用户-角色关联。"""

    __tablename__ = "user_roles"
    __table_args__ = (
        # 同一用户同一角色同一场地唯一，避免重复授权。
        UniqueConstraint("user_id", "role", "venue_id", name="uq_user_role_venue"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True, comment="用户 ID"
    )
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True, comment="角色：STUDENT/VENUE_ADMIN/COLLEGE_ADMIN"
    )
    # 场地管理员授权管理的场地；其他角色为空。
    venue_id: Mapped[int | None] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"), nullable=True, index=True, comment="授权场地（仅场地管理员）"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )

    user: Mapped["User"] = relationship(back_populates="roles")
    venue: Mapped["Venue | None"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<UserRole user_id={self.user_id} role={self.role} venue_id={self.venue_id}>"
