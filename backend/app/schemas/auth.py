"""认证与用户相关的 Pydantic schema（DTO）。

字段严格对齐 API_CONTRACT_V1.md 已冻结字段，不新增未确认字段。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """登录请求体（契约 2.1）。"""

    username: str = Field(..., description="学号（学生）或管理员账号")
    password: str = Field(..., description="密码")


class LoginUserInfo(BaseModel):
    """登录成功响应中的用户简略信息（契约 2.1）。"""

    id: int
    student_no: str | None = None
    name: str
    role: str


class LoginResponseData(BaseModel):
    """登录成功响应 data（契约 2.1）。"""

    token: str
    expires_in: int
    user: LoginUserInfo


class UserMe(BaseModel):
    """当前用户信息（契约 2.2）。"""

    id: int
    student_no: str | None = None
    name: str
    role: str
    credit_score: int
    suspended_until: str | None = None
