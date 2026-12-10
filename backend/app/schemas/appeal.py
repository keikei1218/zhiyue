"""申诉相关 Pydantic schema（DTO）。

字段严格对齐阶段六指令：提交申诉、申诉列表/详情、审核请求。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class AppealSubmitRequest(BaseModel):
    """学生提交申诉请求体。"""

    booking_id: int = Field(ge=1, description="关联爽约预约 ID")
    reason: str = Field(min_length=1, max_length=500, description="申诉理由")


class AppealReviewRequest(BaseModel):
    """管理员审核请求体（对齐契约 8.3：decision=APPROVE/REJECT）。"""

    decision: str = Field(..., description="审核结果：APPROVE / REJECT")
    comment: str | None = Field(default=None, max_length=255, description="审核意见")


class AppealItem(BaseModel):
    """申诉列表/详情项。"""

    id: int
    booking_id: int
    booking_no: str
    user_id: int
    reason: str
    status: str
    no_show_deducted: int
    no_show_at: str | None = None
    reviewed_by: int | None = None
    reviewed_at: str | None = None
    review_comment: str | None = None
    refunded_score: int
    created_at: str | None = None


class AppealListData(BaseModel):
    """申诉分页列表。"""

    items: list[AppealItem]
    total: int
    page: int
    page_size: int
