"""用户路由：当前用户信息。

字段严格对齐 API_CONTRACT_V1.md 2.2 节已冻结字段：
id / student_no / name / role / credit_score / suspended_until。
不新增未经确认的字段（college_id / venue_scopes / roles 等留待确认后实施）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.responses import ok
from app.models.user import User
from app.schemas.auth import UserMe

router = APIRouter(tags=["users"])


def _primary_role(user: User) -> str:
    roles = {ur.role for ur in user.roles}
    for candidate in ("COLLEGE_ADMIN", "VENUE_ADMIN", "STUDENT"):
        if candidate in roles:
            return candidate
    return "STUDENT"


@router.get("/users/me")
def get_me(user: User = Depends(get_current_user)) -> dict:
    """返回当前登录用户信息（从数据库读取最新值）。"""
    account = user.credit_account
    credit_score = account.score if account is not None else 100
    suspended_until = None
    if account is not None and account.suspended_until is not None:
        suspended_until = account.suspended_until.isoformat()

    data = UserMe(
        id=user.id,
        student_no=user.student_no,
        name=user.name,
        role=_primary_role(user),
        credit_score=credit_score,
        suspended_until=suspended_until,
    )
    return ok(data.model_dump())
