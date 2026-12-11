"""管理端操作日志只读接口（阶段七 S7-P0-1）。

- GET /api/admin/audit-logs  操作日志（仅 COLLEGE_ADMIN）

权限与数据范围：
- 仅学院管理员可访问；场地管理员与普通学生一律 403；
  （AuditLog 无场地维度，无法可靠还原日志的场地归属，故不对场地管理员开放）
- 数据范围按「操作者所属学院」过滤：学院管理员只能看到操作者归属本学院的日志，
  沿用管理端学院数据范围约束，不信任前端传入的 college_id 参数；
- 只读，不提供删除 / 修改 / 清空能力，不触碰 AuditLog 历史数据。

筛选支持（全部可选）：
- operator_id 操作人
- action      操作类型
- target_type 业务对象类型
- target_id   业务对象 ID
- start_at / end_at  时间范围（作用于 created_at）

排序：默认最新优先（created_at desc, id desc）。
"""
from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.audit_log import AuditLogItem, AuditLogListData

logger = logging.getLogger("app.admin_audit_log")

router = APIRouter(prefix="/admin/audit-logs", tags=["admin-audit-logs"])


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


def _require_admin(user: User) -> None:
    """仅学院管理员可访问操作日志。

    权限策略（S7-P0-1 Review 确认）：
    - COLLEGE_ADMIN：可访问，数据范围按操作者所属学院过滤；
    - VENUE_ADMIN：403。因 AuditLog 无场地维度，无法可靠还原日志的场地归属，
      开放给场地管理员会导致跨场地信息泄露风险，故采取最保守策略——拒绝访问；
    - 学生 / 未授权角色：一律 403。
    """
    if not scopes.has_role(user, scopes.ROLE_COLLEGE_ADMIN):
        raise ApiError(Code.FORBIDDEN, "仅学院管理员可查看操作日志", http_status=403)


def _to_item(log: AuditLog, operator: User | None) -> AuditLogItem:
    """AuditLog -> 响应项。operator_name 来自 relationship，缺省为 None。"""
    return AuditLogItem(
        id=log.id,
        operator_id=log.operator_id,
        operator_name=operator.name if operator else None,
        action=log.action,
        target_type=log.target_type,
        target_id=log.target_id,
        detail=log.detail,
        ip_address=log.ip_address,
        created_at=log.created_at.isoformat() if log.created_at else None,
    )


@router.get("")
def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    operator_id: int | None = Query(None, description="操作人 ID"),
    action: str | None = Query(None, description="操作类型"),
    target_type: str | None = Query(None, description="业务对象类型"),
    target_id: int | None = Query(None, description="业务对象 ID"),
    start_at: datetime | None = Query(None, description="时间范围起点（含）"),
    end_at: datetime | None = Query(None, description="时间范围终点（含）"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """操作日志列表（只读，分页）。

    - 数据范围：按操作者所属学院过滤，仅返回操作者归属本学院的日志；
    - 排序：created_at desc, id desc（最新优先）；
    - 分页 + 可选筛选，全部条件在服务端强制，不信任前端参数。
    """
    _require_db()
    _require_admin(user)

    base = db.query(AuditLog).outerjoin(User, AuditLog.operator_id == User.id)

    # 数据范围：操作者归属本学院。操作者已删除（operator_id 为 NULL，SET NULL）
    # 的日志不再归属任何学院，普通学院/场地管理员不可见，避免跨院泄露。
    base = base.filter(User.college_id == user.college_id)

    # 可选筛选。
    if operator_id is not None:
        base = base.filter(AuditLog.operator_id == operator_id)
    if action:
        base = base.filter(AuditLog.action == action)
    if target_type:
        base = base.filter(AuditLog.target_type == target_type)
    if target_id is not None:
        base = base.filter(AuditLog.target_id == target_id)
    if start_at is not None:
        base = base.filter(AuditLog.created_at >= start_at)
    if end_at is not None:
        base = base.filter(AuditLog.created_at <= end_at)

    total = base.count()
    logs = (
        base.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # 批量预取操作者，避免 N+1。
    operator_ids = [lg.operator_id for lg in logs if lg.operator_id is not None]
    operators: dict[int, User] = {}
    if operator_ids:
        operators = {
            u.id: u
            for u in db.query(User).filter(User.id.in_(operator_ids)).all()
        }

    items = [_to_item(lg, operators.get(lg.operator_id)) for lg in logs]
    data = AuditLogListData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())
