"""场地模型：场地、开放时间、维护时段。"""
from datetime import datetime, time

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, Time, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Venue(Base):
    """场地信息。

    阶段七扩展（0007）：新增用户可读展示字段与发布状态，不另建平行场地体系。
    - name 保留为内部/历史字段；display_name 为学生端可读名称（缺省回退 name）。
    - category / building / floor / room_label / equipment / image_url 为用户展示字段。
    - publication_status 决定是否进入学生端公开列表（历史测试数据默认 DRAFT）。
    - source 标识数据来源（正式 / 演示 / 历史测试），仅内部使用，不展示给学生。
    """

    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="场地名称")
    # 用户可读展示名称；为空时学生端回退 name。历史场地此字段为 NULL。
    display_name: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="用户可读场地名称（空则回退 name）"
    )
    # 受控场地分类（见 app.core.venue_catalog.VENUE_CATEGORIES）。
    category: Mapped[str | None] = mapped_column(
        String(32), nullable=True, index=True, comment="场地分类（受控枚举）"
    )
    # 建筑/区域、楼层、房间号（位置拆分，便于学生理解）。
    building: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="建筑/区域名称")
    floor: Mapped[str | None] = mapped_column(String(32), nullable=True, comment="楼层")
    room_label: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="房间号/位置标识")
    location: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="位置")
    # 场地已配备设备（JSON 数组，见 venue_catalog.VENUE_EQUIPMENTS）。
    equipment: Mapped[list[str] | None] = mapped_column(JSON, nullable=True, comment="已配备设备（数组）")
    # 场地图片 URL；无真实图片时学生端使用类别图标/渐变占位。
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="场地图片 URL")
    # 发布状态：DRAFT / PUBLISHED / DISABLED（见 venue_catalog）。
    publication_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="DRAFT", index=True, comment="发布状态：DRAFT/PUBLISHED/DISABLED"
    )
    # 数据来源标识：OFFICIAL / DEMO / LEGACY（仅内部使用）。
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="OFFICIAL", comment="数据来源：OFFICIAL/DEMO/LEGACY"
    )
    # 状态：ENABLED 启用 / DISABLED 停用（运营停用，与发布状态正交）。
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
