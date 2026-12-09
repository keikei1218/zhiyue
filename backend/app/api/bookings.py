"""预约路由（S4-3）。

本阶段只实现创建：
- ``POST /api/bookings``  创建预约（学生本人，身份取自 Token）

列表 / 详情 / 取消 / 审批不在本阶段范围，不在此文件预留占位实现。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.models.user import User
from app.schemas.booking import BookingCreateRequest
from app.services.booking_service import create_booking

logger = logging.getLogger("app.booking")

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("")
def create_booking_endpoint(
    payload: BookingCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """创建预约。

    - 预约人身份一律取自 Token，不接受客户端传入 user_id（Schema 已 ``extra=forbid``）；
    - 仅纯学生可创建（管理员账号不具备学生预约资格，返回 403）；
    - 所有业务规则由服务层在同一事务内最终判定。
    """
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)

    if not scopes.is_student(user):
        raise ApiError(Code.FORBIDDEN, "仅学生可创建预约", http_status=403)

    data = create_booking(db, user=user, payload=payload)
    return ok(data.model_dump())
