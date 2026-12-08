"""管理端用户与角色管理接口（M1-3）。

接口对齐 API_CONTRACT_V1.md 9.2 节：
- GET  /api/admin/users            用户列表（COLLEGE_ADMIN，限所属学院，手机号脱敏）
- GET  /api/admin/users/{id}       用户详情（COLLEGE_ADMIN）
- PATCH /api/admin/users/{id}/role 调整角色（COLLEGE_ADMIN）
- POST /api/admin/users/{id}/suspend 停权/恢复（COLLEGE_ADMIN）

权限与数据范围：
- 所有接口要求 COLLEGE_ADMIN 角色，且仅能操作所属学院（college_id）范围。
- 数据范围校验由 require_college_scope 依赖强制执行，不信任前端参数。
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_college_scope
from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.user_role import UserRole
from app.schemas.admin import (
    AdminUserBrief,
    AdminUserListData,
    RoleUpdateRequest,
    SuspendRequest,
)

# 审计操作类型常量（与契约 10.2 操作日志语义一致）。
_ACTION_ROLE_CHANGE = "role_change"
_ACTION_SUSPEND = "suspend"

router = APIRouter(prefix="/admin", tags=["admin"])

# 角色更新时允许的角色集合（契约三类角色）。
_ALLOWED_ROLES = {scopes.ROLE_STUDENT, scopes.ROLE_VENUE_ADMIN, scopes.ROLE_COLLEGE_ADMIN}


def _mask_phone(phone: str | None) -> str | None:
    """手机号脱敏：保留前 3 后 4，中间打码；不足 7 位则整体打码。"""
    if not phone:
        return None
    if len(phone) >= 7:
        return f"{phone[:3]}****{phone[-4:]}"
    return "****"


def _require_db() -> None:
    """数据库未就绪时返回 500（系统故障，非认证失败）。"""
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


def _write_audit(
    db: Session,
    operator_id: int,
    action: str,
    target_id: int,
    detail: dict,
) -> None:
    """写一条审计日志（与业务更新同事务，随后续 commit 一并提交）。

    约束：
    - 仅记录可追溯的操作信息，不含密码、JWT 或完整认证凭据。
    - 不在此处单独 commit；与业务变更共用同一事务，业务失败则审计一并回滚。
    """
    db.add(
        AuditLog(
            operator_id=operator_id,
            action=action,
            target_type="user",
            target_id=target_id,
            detail=json.dumps(detail, ensure_ascii=False),
        )
    )


def _to_brief(user: User) -> AdminUserBrief:
    return AdminUserBrief(
        id=user.id,
        student_no=user.student_no,
        name=user.name,
        role=scopes.primary_role(user),
        phone=_mask_phone(user.phone),
        college_id=user.college_id,
        is_active=user.is_active,
    )


def _get_scoped_user(user_id: int, college_id: int, db: Session) -> User:
    """按学院范围取用户，越界或不存在返回 404（不泄露存在性）。"""
    user = db.get(User, user_id)
    if user is None or user.college_id != college_id:
        raise ApiError(Code.NOT_FOUND, "资源不存在", http_status=404)
    return user


@router.get("/users")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    college_id: int = Depends(require_college_scope),
    db: Session = Depends(get_db),
) -> dict:
    """用户列表：仅返回所属学院用户，手机号脱敏。"""
    _require_db()
    offset = (page - 1) * page_size
    base = db.query(User).filter(User.college_id == college_id)
    total = base.count()
    items = base.order_by(User.id).offset(offset).limit(page_size).all()
    data = AdminUserListData(
        items=[_to_brief(u) for u in items],
        total=total,
        page=page,
        page_size=page_size,
    )
    return ok(data.model_dump())


@router.get("/users/{user_id}")
def get_user(
    user_id: int,
    college_id: int = Depends(require_college_scope),
    db: Session = Depends(get_db),
) -> dict:
    """用户详情：仅限所属学院范围。"""
    _require_db()
    user = _get_scoped_user(user_id, college_id, db)
    return ok(_to_brief(user).model_dump())


@router.patch("/users/{user_id}/role")
def update_role(
    user_id: int,
    body: RoleUpdateRequest,
    college_id: int = Depends(require_college_scope),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """调整用户角色：仅限所属学院范围；角色限定契约三类；写审计。"""
    _require_db()
    if body.role not in _ALLOWED_ROLES:
        raise ApiError(Code.VALIDATION_ERROR, "非法角色", http_status=422)

    user = _get_scoped_user(user_id, college_id, db)

    # 场地管理员需提供 venue_id；其他角色不关联场地。
    if body.role == scopes.ROLE_VENUE_ADMIN and body.venue_id is None:
        raise ApiError(Code.VALIDATION_ERROR, "场地管理员需指定授权场地", http_status=422)

    # 记录修改前角色信息（不含密码/token 等敏感字段）。
    before = [
        {"role": ur.role, "venue_id": ur.venue_id}
        for ur in db.query(UserRole).filter(UserRole.user_id == user.id).all()
    ]

    # 清除现有角色，写入新角色（单一主角色模型；多角色机制待契约确认后扩展）。
    db.query(UserRole).filter(UserRole.user_id == user.id).delete()
    new_role = UserRole(
        user_id=user.id,
        role=body.role,
        venue_id=body.venue_id if body.role == scopes.ROLE_VENUE_ADMIN else None,
    )
    db.add(new_role)

    # 审计：操作者、目标、修改前后角色（与业务变更同事务提交）。
    _write_audit(
        db,
        operator_id=current_user.id,
        action=_ACTION_ROLE_CHANGE,
        target_id=user.id,
        detail={
            "before": before,
            "after": {"role": body.role, "venue_id": new_role.venue_id},
        },
    )

    db.commit()
    db.refresh(user)
    return ok(_to_brief(user).model_dump())


@router.post("/users/{user_id}/suspend")
def suspend_user(
    user_id: int,
    body: SuspendRequest,
    college_id: int = Depends(require_college_scope),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """停权/恢复：仅限所属学院范围；不可停权自己（防止锁死自身账号）。"""
    _require_db()

    # 不允许学院管理员停权自己。
    if user_id == current_user.id:
        raise ApiError(Code.VALIDATION_ERROR, "不能停权自己", http_status=422)

    user = _get_scoped_user(user_id, college_id, db)
    user.is_active = not body.suspend

    # 审计：操作者、目标、停权/恢复操作（与业务变更同事务提交）。
    _write_audit(
        db,
        operator_id=current_user.id,
        action=_ACTION_SUSPEND,
        target_id=user.id,
        detail={"suspend": body.suspend},
    )

    db.commit()
    db.refresh(user)
    return ok(_to_brief(user).model_dump())
