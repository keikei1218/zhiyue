"""认证与权限依赖注入。

- get_current_user：解析 Bearer Token -> 查库 -> 返回当前用户（含最新角色）。
- 角色信息一律从数据库读取，不信任 token 中的角色（token 本身也不含角色）。
- 数据范围（学院/场地）的完整校验属 M1-3，本模块仅提供身份与角色加载基础。
"""
from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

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


def require_roles(*allowed: str):
    """角色校验依赖工厂（M1-2 提供基础能力，完整权限矩阵属 M1-3）。

    返回一个依赖：校验当前用户是否持有 allowed 中的任一角色，
    不满足时返回 403。数据范围校验由 M1-3 独立叠加。
    """

    def _checker(user: User = Depends(get_current_user)) -> User:
        user_roles = {ur.role for ur in user.roles}
        if not (user_roles & set(allowed)):
            raise ApiError(Code.FORBIDDEN, "无权限访问该资源", http_status=403)
        return user

    return _checker
