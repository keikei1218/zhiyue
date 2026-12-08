"""场地模型：场地、开放时间、维护时段。"""
from datetime import datetime, time

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, Time, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Venue(Base):
    """场地信息。"""

    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="场地名称")
    location: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="位置")
    # 状态：ENABLED 启用 / DISABLED 停用。
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ENABLED", comment="状态：ENABLED/DISABLED"
    )
    college_id: Mapped[int | None] = mapped_column(
        ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True, index=True, comment="所属学院"
    )
    # 容量：可空，空=未配置（非无限容量）；非空时须大于 0（应用层校验）。
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="容量（可空，空=未配置）")
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="场地描述")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )

    college: Mapped["College | None"] = relationship(back_populates="venues")
    hours: Mapped[list["VenueHours"]] = relationship(
        back_populates="venue", cascade="all, delete-orphan"
    )
    maintenances: Mapped[list["VenueMaintenance"]] = relationship(
        back_populates="venue", cascade="all, delete-orphan"
    )
    special_rules: Mapped[list["VenueSpecialRule"]] = relationship(
        back_populates="venue", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Venue id={self.id} name={self.name} status={self.status}>"


class VenueHours(Base):
    """场地开放时间（可按星期配置）。"""

    __tablename__ = "venue_hours"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True, comment="场地 ID"
    )
    # 星期：0=周一 ... 6=周日；为空表示每天（默认规则）。
    weekday: Mapped[int | None] = mapped_column(nullable=True, comment="星期 0-6，空=每天")
    open_time: Mapped[time] = mapped_column(Time, nullable=False, comment="开放开始时间")
    close_time: Mapped[time] = mapped_column(Time, nullable=False, comment="开放结束时间")

    venue: Mapped["Venue"] = relationship(back_populates="hours")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<VenueHours venue_id={self.venue_id} weekday={self.weekday} {self.open_time}-{self.close_time}>"


class VenueMaintenance(Base):
    """场地维护时段（期间不可预约）。"""

    __tablename__ = "venue_maintenance"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True, comment="场地 ID"
    )
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="维护开始时间")
    end_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="维护结束时间")
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="维护原因")

    venue: Mapped["Venue"] = relationship(back_populates="maintenances")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<VenueMaintenance venue_id={self.venue_id} {self.start_at}-{self.end_at}>"
