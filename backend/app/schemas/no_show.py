"""爽约名单管理端只读 DTO（阶段七 7-C）。

仅用于管理后台展示，不提供手工扣分/改状态能力；真实扣分由 no_show_service
自动结算，申诉返还由 appeal_service 处理。
"""
from __future__ import annotations

from pydantic import BaseModel


class NoShowItem(BaseModel):
    """爽约名单列表项。"""

    settlement_id: int
    booking_id: int
    booking_no: str
    user_id: int
    user_name: str | None = None
    student_no: str | None = None
    venue_id: int
    venue_name: str | None = None
    start_at: str | None = None
    end_at: str | None = None
    settled_at: str | None = None
    deducted_score: int
    suspension_applied: bool
    current_score: int | None = None
    appeal_id: int | None = None
    appeal_status: str | None = None
    appeal_reviewed: bool = False


class NoShowListData(BaseModel):
    """爽约名单分页响应。"""

    items: list[NoShowItem]
    total: int
    page: int
    page_size: int
