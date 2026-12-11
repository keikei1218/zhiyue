"""管理端利用率统计 DTO（阶段七 7-F）。

仅用于管理后台展示场地利用率统计，不提供修改/删除/清空能力；
字段严格对齐 API_CONTRACT_V1.md 10.1 节的响应结构，不虚构字段。

利用率口径：利用率 = 统计周期内有效预约时长 / 统计周期内场地开放时长。
"""
from __future__ import annotations

from pydantic import BaseModel


class VenueUtilizationItem(BaseModel):
    """单场地利用率统计项。"""

    venue_id: int
    venue_name: str | None = None
    utilization: float
    total_booked_minutes: int
    total_open_minutes: int


class UtilizationData(BaseModel):
    """利用率统计响应（可选指定场地或全院汇总）。"""

    utilization: float
    total_booked_minutes: int
    total_open_minutes: int
    by_venue: list[VenueUtilizationItem]
