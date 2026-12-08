"""认证与权限依赖注入。

- get_current_user：解析 Bearer Token -> 查库 -> 返回当前用户（含最新角色）。
- 角色信息一律从数据库读取，不信任 token 中的角色（token 本身也不含角色）。
- require_roles / require_college_admin / require_venue_admin：角色权限依赖。
- require_venue_in_scope / require_college_scope / require_self：数据范围校验（M1-3）。
"""
from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core import scopes
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.jwt_token import TokenError, decode_token, extract_user_id
from app.core.responses import ApiError
from app.models.user import User

# Bearer 方案：auto_error=False，便于我们自行控制 401 响应。
_bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(code: int, message: str) -> ApiError:
    return ApiError(code, message, http_status=401)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """认证依赖：解析 token、查库，返回当前有效用户。

    任何认证失败（缺失/无效/过期/用户不存在/停用）统一返回 401。
    """
    if credentials is None:
        raise _unauthorized(Code.UNAUTHORIZED, "未登录或登录态失效")

    token = credentials.credentials
    try:
        payload = decode_token(token)
        user_id = extract_user_id(payload)
    except TokenError as exc:
        raise _unauthorized(exc.code, exc.message) from None

    if not DB_READY:
        # 数据库未就绪：系统级故障（非认证失败），返回 500 + 10500。
        # 与"token 缺失/无效/过期（401）"严格区分。
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized(Code.UNAUTHORIZED, "用户不存在或登录态失效")
    if not user.is_active:
        # 用户已被停用：视为认证失效（不暴露停用细节），前端清除登录态。
        raise _unauthorized(Code.UNAUTHORIZED, "登录态已失效")

    # 角色信息随 User.roles relationship 懒加载；此处仅返回用户对象，
    # 具体角色/数据范围校验在 M1-3 的 require_roles 等依赖中实现。
    return user


def _forbidden() -> ApiError:
    return ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)


def require_roles(*allowed: str):
    """角色校验依赖工厂。

    返回一个依赖：校验当前用户是否持有 allowed 中的任一角色（基于数据库真实角色集合），
    不满足时返回 403。数据范围校验由 require_*_scope 独立叠加，不在此处理。
    """

    def _checker(user: User = Depends(get_current_user)) -> User:
        if not scopes.has_role(user, *allowed):
            raise _forbidden()
        return user

    return _checker


def require_college_admin(user: User = Depends(get_current_user)) -> User:
    """学院管理员角色依赖：不持有 COLLEGE_ADMIN 即 403。"""
    if not scopes.has_role(user, scopes.ROLE_COLLEGE_ADMIN):
        raise _forbidden()
    return user


def require_venue_admin(user: User = Depends(get_current_user)) -> User:
    """场地管理员角色依赖：不持有 VENUE_ADMIN 即 403。"""
    if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN):
        raise _forbidden()
    return user


def require_college_scope(user: User = Depends(get_current_user)) -> int:
    """学院管理员学院范围校验。

    返回当前学院管理员的 college_id；若未配置学院（college_id 为空）则 403。
    调用方据此过滤/校验目标数据的学院归属。
    """
    user = require_college_admin(user)
    college_id = scopes.college_admin_scope(user)
    if college_id is None:
        raise _forbidden()
    return college_id


def require_venue_in_scope(venue_id: int):
    """场地范围校验依赖工厂。

    校验当前用户（场地管理员）是否被授权管理指定 venue_id，
    越权返回 403。学院管理员拥有全院场地管理权限，不受单场地限制。
    """

    def _checker(user: User = Depends(get_current_user)) -> User:
        # 学院管理员拥有全院场地读写，直接放行。
        if scopes.has_role(user, scopes.ROLE_COLLEGE_ADMIN):
            return user
        if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN):
            raise _forbidden()
        if venue_id not in scopes.venue_admin_scope(user):
            raise _forbidden()
        return user

    return _checker


def require_self(target_user_id: int):
    """学生本人数据范围依赖工厂。

    校验目标资源是否属于当前用户本人；非本人且非管理员则 403。
    管理员（场地/学院）访问他人数据由具体业务接口另行控制。
    """

    def _checker(user: User = Depends(get_current_user)) -> User:
        if scopes.has_role(user, scopes.ROLE_COLLEGE_ADMIN, scopes.ROLE_VENUE_ADMIN):
            return user
        if user.id != target_user_id:
            raise _forbidden()
        return user

    return _checker
