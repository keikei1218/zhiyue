"""学院模型。"""
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class College(Base):
    """学院（组织）信息。"""

    __tablename__ = "colleges"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, comment="学院名称")
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, comment="学院编码")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )

    users: Mapped[list["User"]] = relationship(back_populates="college")
    venues: Mapped[list["Venue"]] = relationship(back_populates="college")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<College id={self.id} name={self.name}>"
