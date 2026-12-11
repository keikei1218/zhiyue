"""管理端场地利用率统计接口（阶段七 7-F）。

- GET /api/admin/stats/utilization  场地利用率统计（COLLEGE_ADMIN / VENUE_ADMIN）

权限与数据范围：
- COLLEGE_ADMIN：仅所属学院场地；
- VENUE_ADMIN：仅授权场地；
- 学生访问一律 403；未登录 401。

只读计算，不修改预约/信用/审计数据，不提供任何写接口。
"""
from __future__ import annotations

import logging
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.models.user import User
from app.models.venue import Venue
from app.schemas.stat import UtilizationData
from app.services.utilization_service import query_utilization

logger = logging.getLogger("app.admin_utilization")

router = APIRouter(prefix="/admin/stats", tags=["admin-stats"])


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


def _require_admin(user: User) -> None:
    if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN, scopes.ROLE_COLLEGE_ADMIN):
        raise ApiError(Code.FORBIDDEN, "仅管理员可查看利用率统计", http_status=403)


@router.get("/utilization")
def get_utilization(
    start_date: date = Query(..., description="统计开始日期（含，YYYY-MM-DD）"),
    end_date: date = Query(..., description="统计结束日期（含，YYYY-MM-DD）"),
    venue_id: int | None = Query(None, description="指定场地（不传则统计授权范围内全部场地）"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """场地利用率统计（只读）。

    - COLLEGE_ADMIN：统计所属学院全部场地（或指定本学院场地）；
    - VENUE_ADMIN：统计授权场地（或指定授权场地）；
    - venue_id 越权返回 403，不泄露存在性；
    - start_date > end_date 返回 422。
    """
    _require_db()
    _require_admin(user)

    if start_date > end_date:
        raise ApiError(
            Code.VALIDATION_ERROR, "开始日期不能晚于结束日期", http_status=422
        )

    # 数据范围：后端强制，不信任前端 venue_id。
    roles = scopes.get_user_roles(user)
    if scopes.ROLE_COLLEGE_ADMIN in roles:
        scope_q = db.query(Venue.id).filter(Venue.college_id == user.college_id)
    elif scopes.ROLE_VENUE_ADMIN in roles:
        venue_scope = scopes.venue_admin_scope(user)
        if venue_scope:
            scope_q = db.query(Venue.id).filter(Venue.id.in_(venue_scope))
        else:
            scope_q = db.query(Venue.id).filter(Venue.id == -1)
    else:  # pragma: no cover - _require_admin 已拦截
        raise ApiError(Code.FORBIDDEN, "仅管理员可查看利用率统计", http_status=403)

    if venue_id is not None:
        # 指定场地必须落在授权范围内，越权 403（不泄露存在性）。
        allowed = {row[0] for row in scope_q.all()}
        if venue_id not in allowed:
            raise ApiError(Code.FORBIDDEN, "无权限查看该场地统计", http_status=403)
        venue_ids = [venue_id]
    else:
        venue_ids = [row[0] for row in scope_q.all()]

    result = query_utilization(db, venue_ids=venue_ids, start=start_date, end=end_date)
    data = UtilizationData(**result)
    return ok(data.model_dump())
