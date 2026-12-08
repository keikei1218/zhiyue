"""用户模型。

角色采用 STRING 枚举，与 API 契约一致：
STUDENT / VENUE_ADMIN / COLLEGE_ADMIN。
用户与角色的多对多关系（含场地范围）由 user_role 关联表承载。
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    """用户（学生 / 管理员）。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # 学号：学生唯一标识；管理员可为空或使用工号。
    student_no: Mapped[str | None] = mapped_column(
        String(32), nullable=True, unique=True, index=True, comment="学号（学生唯一）"
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False, comment="姓名")
    # 密码散列：使用哈希存储，禁止明文（后续登录模块落地）。
    password_hash: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="密码哈希"
    )
    phone: Mapped[str | None] = mapped_column(
        String(20), nullable=True, unique=True, index=True, comment="手机号（脱敏展示）"
    )
    college_id: Mapped[int | None] = mapped_column(
        ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True, index=True, comment="所属学院"
    )
    # 是否启用（停用账号不可登录，区别于信用停权）。
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, comment="账号是否启用")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )

    college: Mapped["College | None"] = relationship(back_populates="users")
    roles: Mapped[list["UserRole"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    credit_account: Mapped["CreditAccount | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.id} name={self.name} student_no={self.student_no}>"
