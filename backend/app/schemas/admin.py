"""管理端用户与角色管理相关 schema（M1-3）。

字段严格对齐 API_CONTRACT_V1.md 9.2 节；手机号默认脱敏。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class AdminUserBrief(BaseModel):
    """用户列表项（手机号已脱敏）。"""

    id: int
    student_no: str | None = None
    name: str
    role: str
    phone: str | None = None  # 已脱敏
    college_id: int | None = None
    is_active: bool


class AdminUserListData(BaseModel):
    """用户列表响应 data。"""

    items: list[AdminUserBrief]
    total: int
    page: int
    page_size: int


class RoleUpdateRequest(BaseModel):
    """调整用户角色请求体。

    role 仅接受契约三类角色；venue_id 用于场地管理员授权场地（可选）。
    """

    role: str = Field(..., description="STUDENT / VENUE_ADMIN / COLLEGE_ADMIN")
    venue_id: int | None = Field(None, description="场地管理员授权场地（仅 VENUE_ADMIN 需要）")


class SuspendRequest(BaseModel):
    """停权/恢复请求体。"""

    suspend: bool = Field(..., description="true 停权 / false 恢复")
