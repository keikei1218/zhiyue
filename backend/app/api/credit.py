"""S6-4 学生信用查询接口（对齐 API_CONTRACT_V1 第 7 节）。

- GET /api/users/me/credit          我的信用概览（credit_score / suspended_until / suspended / no_show_count）
- GET /api/users/me/credit-records  我的积分流水（分页）
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.core.time_utils import format_shanghai
from app.models.user import User
from app.services import credit_service

logger = logging.getLogger("app.credit")

router = APIRouter(prefix="/users/me", tags=["credit"])


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


@router.get("/credit")
def credit_summary_endpoint(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """我的信用概览（对齐契约 7.1，扩展 suspended / no_show_count）。"""
    _require_db()
    summary = credit_service.get_credit_summary(db, user.id)
    suspended_until = summary["suspended_until"]
    data = {
        "credit_score": summary["score"],
        "suspended": summary["suspended"],
        "suspended_until": format_shanghai(suspended_until) if suspended_until else None,
        "no_show_count": summary["no_show_count"],
    }
    return ok(data)


@router.get("/credit-records")
def credit_records_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """我的积分流水（对齐契约 7.2，分页倒序）。"""
    _require_db()
    rows, total = credit_service.list_credit_records(db, user.id, page=page, page_size=page_size)
    items = [
        {
            "id": r.id,
            "type": r.type,
            "change": r.change,
            "balance_after": r.balance_after,
            "reason": r.reason,
            "related_booking_id": r.related_booking_id,
            "created_at": format_shanghai(r.created_at) if r.created_at else None,
        }
        for r in rows
    ]
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})
