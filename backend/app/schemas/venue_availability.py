"""空档查询响应 Schema（S4-2-2，对应《API_CONTRACT_V2 草案》§2.2）。

所有时间字符串均为北京时间墙钟 ``YYYY-MM-DDTHH:mm:ss``，
不带 Z、不带时区偏移、不做二次时区转换。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class SlotItem(BaseModel):
    """合并后的连续可预约区间（30 分钟刻度）。"""

    start_at: str
    end_at: str


class RuleHint(BaseModel):
    """场地静态规则提示；仅表示「提交后可能进入 PENDING_APPROVAL」，不含输入判定。"""

    rule_types: list[str] = Field(default_factory=list)
    requires_approval_possible: bool = False


class AvailableVenueItem(BaseModel):
    """单个可预约场地及其可用时段。"""

    venue_id: int
    name: str
    # 阶段七：用户可读名称（display_name 优先，缺失回退 name），学生端不展示内部编码。
    display_name: str | None = None
    location: str | None = None
    capacity: int | None = None
    college_id: int | None = None
    college_name: str | None = None
    slots: list[SlotItem] = Field(default_factory=list)
    available_minutes: int = 0
    rule_hint: RuleHint = Field(default_factory=RuleHint)


class WindowInfo(BaseModel):
    """本次查询的滚动 72 小时窗口（含两端）。"""

    now: str
    latest_bookable_at: str


class AvailableData(BaseModel):
    """GET /api/venues/available 的 data。"""

    date: str
    window: WindowInfo
    items: list[AvailableVenueItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20
