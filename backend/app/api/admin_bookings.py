"""管理端预约审批接口（S4-6）。

接口对齐 API_CONTRACT_V1.md 5 节：
- GET  /api/admin/bookings/pending          待审批列表（VENUE_ADMIN / COLLEGE_ADMIN）
- POST /api/admin/bookings/{id}/approve     审批通过/拒绝

权限与数据范围：
- VENUE_ADMIN：仅可查看/审批授权场地集合内的预约；
- COLLEGE_ADMIN：仅可查看/审批所属学院场地内的预约；
- 学生访问一律 403。
审批人从 Token 获取，审批时间由服务端生成。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.models.user import User
from app.schemas.booking import (
    ApproveData,
    ApproveRequest,
    PendingListData,
)
from app.services.booking_service import approve_booking, list_pending_bookings

logger = logging.getLogger("app.admin_booking")

router = APIRouter(prefix="/admin/bookings", tags=["admin-bookings"])


def _require_admin(user: User) -> None:
    """校验当前用户为管理员（VENUE_ADMIN 或 COLLEGE_ADMIN），学生返回 403。"""
    if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN, scopes.ROLE_COLLEGE_ADMIN):
        raise ApiError(Code.FORBIDDEN, "仅管理员可访问审批功能", http_status=403)


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


@router.get("/pending")
def list_pending_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """待审批预约列表。

    - 仅返回 PENDING_APPROVAL 状态的预约；
    - VENUE_ADMIN 仅看到授权场地；COLLEGE_ADMIN 仅看到所属学院场地；
    - 数据库分页，稳定排序（created_at ASC, id ASC）。
    """
    _require_db()
    _require_admin(user)

    items, total = list_pending_bookings(
        db, admin=user, page=page, page_size=page_size
    )
    data = PendingListData(
        items=items,  # type: ignore[arg-type]
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@router.post("/{booking_id}/approve")
def approve_endpoint(
    booking_id: int,
    payload: ApproveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """审批预约（通过/拒绝）。

    - 审批人从 Token 获取，不接受客户端提交 approver_id；
    - 审批时间由服务端生成；
    - APPROVE：PENDING_APPROVAL → PENDING_CHECKIN，审批前重新复核场地可用性；
    - REJECT：PENDING_APPROVAL → REJECTED，释放时段；
    - 仅 PENDING_APPROVAL 可审批，重复审批返回 30011；
    - 越权（非授权场地）统一返回 404，不泄露存在性。
    """
    _require_db()
    _require_admin(user)

    data = approve_booking(
        db,
        admin=user,
        booking_id=booking_id,
        decision=payload.decision,
        comment=payload.comment,
    )
    return ok(ApproveData(**data).model_dump())
