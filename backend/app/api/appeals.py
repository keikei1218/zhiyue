"""S6-3 申诉接口（对齐 API_CONTRACT_V1 第 8 节）。

- POST /api/bookings/{booking_id}/appeal       学生提交申诉（{reason}）
- GET  /api/appeals/my                         学生本人申诉列表
- GET  /api/appeals/my/{id}                    学生本人申诉详情
- GET  /api/admin/appeals/pending              管理员待审核列表
- GET  /api/admin/appeals                      管理员全部列表（可按状态筛选）
- GET  /api/admin/appeals/{id}                 管理员申诉详情
- POST /api/admin/appeals/{id}/review          管理员审核（{decision: APPROVE/REJECT, comment}）

权限与数据范围：
- 学生仅访问本人申诉（越权统一 404）；
- 管理员（VENUE_ADMIN / COLLEGE_ADMIN）可审核；数据范围校验按 scopes 执行。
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
from app.schemas.appeal import (
    AppealItem,
    AppealListData,
    AppealReviewRequest,
    AppealSubmitRequest,
)
from app.services import appeal_service

logger = logging.getLogger("app.appeal")

router = APIRouter(tags=["appeals"])

admin_router = APIRouter(prefix="/admin/appeals", tags=["admin-appeals"])


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


def _require_admin(user: User) -> None:
    if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN, scopes.ROLE_COLLEGE_ADMIN):
        raise ApiError(Code.FORBIDDEN, "仅管理员可访问申诉审核功能", http_status=403)


def _to_item(view: appeal_service.AppealView) -> AppealItem:
    return AppealItem(
        id=view.id,
        booking_id=view.booking_id,
        booking_no=view.booking_no,
        user_id=view.user_id,
        reason=view.reason,
        status=view.status,
        no_show_deducted=view.no_show_deducted,
        no_show_at=view.no_show_at,
        reviewed_by=view.reviewed_by,
        reviewed_at=view.reviewed_at,
        review_comment=view.review_comment,
        refunded_score=view.refunded_score,
        created_at=view.created_at,
    )


@router.post("/bookings/{booking_id}/appeal")
def submit_appeal_endpoint(
    booking_id: int,
    payload: AppealSubmitRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """学生提交申诉（对齐契约 8.2）。"""
    _require_db()
    view = appeal_service.submit_appeal(
        db, user=user, booking_id=booking_id, reason=payload.reason
    )
    return ok(_to_item(view).model_dump())


@router.get("/appeals/my")
def list_my_appeals_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """学生本人申诉列表。"""
    _require_db()
    views, total = appeal_service.list_my_appeals(db, user_id=user.id, page=page, page_size=page_size)
    data = AppealListData(
        items=[_to_item(v) for v in views],
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@router.get("/appeals/my/{appeal_id}")
def get_my_appeal_endpoint(
    appeal_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """学生本人申诉详情。"""
    _require_db()
    view = appeal_service.get_my_appeal(db, user_id=user.id, appeal_id=appeal_id)
    return ok(_to_item(view).model_dump())


@admin_router.get("/pending")
def list_pending_appeals_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """管理员待审核申诉列表。"""
    _require_db()
    _require_admin(user)
    views, total = appeal_service.list_pending_appeals(db, page=page, page_size=page_size)
    data = AppealListData(
        items=[_to_item(v) for v in views],
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@admin_router.get("")
def list_all_appeals_endpoint(
    status: str | None = Query(None, description="状态筛选：PENDING/APPROVED/REJECTED"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """管理员全部申诉列表。"""
    _require_db()
    _require_admin(user)
    views, total = appeal_service.list_all_appeals(db, status=status, page=page, page_size=page_size)
    data = AppealListData(
        items=[_to_item(v) for v in views],
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@admin_router.get("/{appeal_id}")
def get_appeal_detail_endpoint(
    appeal_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """管理员申诉详情。"""
    _require_db()
    _require_admin(user)
    view = appeal_service.get_appeal_detail(db, appeal_id=appeal_id)
    return ok(_to_item(view).model_dump())


@admin_router.post("/{appeal_id}/review")
def review_appeal_endpoint(
    appeal_id: int,
    payload: AppealReviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """管理员审核（对齐契约 8.3：decision=APPROVE/REJECT）。"""
    _require_db()
    _require_admin(user)
    if payload.decision == "APPROVE":
        view = appeal_service.approve_appeal(db, admin=user, appeal_id=appeal_id, comment=payload.comment)
    elif payload.decision == "REJECT":
        view = appeal_service.reject_appeal(db, admin=user, appeal_id=appeal_id, comment=payload.comment)
    else:
        raise ApiError(Code.BAD_REQUEST, "decision 必须为 APPROVE 或 REJECT", http_status=400)
    return ok(_to_item(view).model_dump())
