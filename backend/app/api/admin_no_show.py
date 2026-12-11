"""管理端爽约名单只读接口（阶段七 7-C）。

- GET /api/admin/no-shows  爽约名单（COLLEGE_ADMIN / VENUE_ADMIN）

权限与数据范围：
- COLLEGE_ADMIN：仅所属学院场地的爽约记录；
- VENUE_ADMIN：仅授权场地的爽约记录；
- 学生访问一律 403。

本模块只读展示，复用 NoShowSettlement / Booking / Venue / CreditAccount / Appeal
现有数据，不新增手工扣分或改状态能力。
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
from app.models.appeal import Appeal
from app.models.booking import Booking
from app.models.credit import CreditAccount
from app.models.no_show import NoShowSettlement
from app.models.user import User
from app.models.venue import Venue
from app.schemas.no_show import NoShowItem, NoShowListData

logger = logging.getLogger("app.admin_no_show")

router = APIRouter(prefix="/admin/no-shows", tags=["admin-no-shows"])


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


def _require_admin(user: User) -> None:
    if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN, scopes.ROLE_COLLEGE_ADMIN):
        raise ApiError(Code.FORBIDDEN, "仅管理员可查看爽约名单", http_status=403)


@router.get("")
def list_no_shows(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """爽约名单（只读，分页）。

    - 以 NoShowSettlement 为主表，联查 Booking / Venue / User / CreditAccount / Appeal；
    - COLLEGE_ADMIN 仅看所属学院场地；VENUE_ADMIN 仅看授权场地；
    - 返回实际扣分、当前信用分、关联申诉状态。
    """
    _require_db()
    _require_admin(user)

    roles = scopes.get_user_roles(user)
    base = db.query(NoShowSettlement).join(Booking, NoShowSettlement.booking_id == Booking.id)

    if scopes.ROLE_COLLEGE_ADMIN in roles:
        base = base.join(Venue, Booking.venue_id == Venue.id).filter(
            Venue.college_id == user.college_id
        )
    elif scopes.ROLE_VENUE_ADMIN in roles:
        venue_ids = scopes.venue_admin_scope(user)
        if venue_ids:
            base = base.filter(Booking.venue_id.in_(venue_ids))
        else:
            base = base.filter(Booking.venue_id == -1)

    total = base.count()
    settlements = (
        base.order_by(NoShowSettlement.settled_at.desc(), NoShowSettlement.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # 批量预取关联数据，避免 N+1。
    booking_ids = [s.booking_id for s in settlements]
    user_ids = list({s.user_id for s in settlements})

    bookings = {b.id: b for b in db.query(Booking).filter(Booking.id.in_(booking_ids)).all()} if booking_ids else {}
    venues = {}
    venue_ids = list({b.venue_id for b in bookings.values()})
    if venue_ids:
        venues = {v.id: v for v in db.query(Venue).filter(Venue.id.in_(venue_ids)).all()}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    accounts = (
        {a.user_id: a for a in db.query(CreditAccount).filter(CreditAccount.user_id.in_(user_ids)).all()}
        if user_ids
        else {}
    )
    appeals = (
        {a.booking_id: a for a in db.query(Appeal).filter(Appeal.booking_id.in_(booking_ids)).all()}
        if booking_ids
        else {}
    )

    items: list[NoShowItem] = []
    for s in settlements:
        booking = bookings.get(s.booking_id)
        venue = venues.get(booking.venue_id) if booking else None
        u = users.get(s.user_id)
        account = accounts.get(s.user_id)
        appeal = appeals.get(s.booking_id)

        items.append(
            NoShowItem(
                settlement_id=s.id,
                booking_id=s.booking_id,
                booking_no=booking.booking_no if booking else None,
                user_id=s.user_id,
                user_name=u.name if u else None,
                student_no=u.student_no if u else None,
                venue_id=booking.venue_id if booking else None,
                venue_name=(venue.display_name or venue.name) if venue else None,
                start_at=booking.start_at.isoformat() if booking and booking.start_at else None,
                end_at=booking.end_at.isoformat() if booking and booking.end_at else None,
                settled_at=s.settled_at.isoformat() if s.settled_at else None,
                deducted_score=s.deducted_score,
                suspension_applied=s.suspension_applied,
                current_score=account.score if account else None,
                appeal_id=appeal.id if appeal else None,
                appeal_status=appeal.status if appeal else None,
                appeal_reviewed=bool(appeal and appeal.reviewed_at),
            )
        )

    data = NoShowListData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())
