"""认证路由：登录。

安全约束（M1-2）：
- 账号不存在 / 密码错误 / 密码哈希为空 / 账号停用 -> 统一 401 + 30012，
  不区分具体原因，避免账号枚举、不暴露账号是否存在或是否停用。
- 密码超 72 UTF-8 字节 -> 422（参数错误），不进入 bcrypt。
- 不返回密码哈希，不写密码/token 进日志。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.codes import AUTH_CREDENTIALS_INVALID
from app.core.database import DB_READY, get_db
from app.core.jwt_token import create_access_token
from app.core.responses import ApiError, ok
from app.core.security import (
    BCRYPT_MAX_BYTES,
    password_byte_length,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponseData

router = APIRouter(tags=["auth"])
logger = logging.getLogger("app.auth")


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    """登录：校验凭据，成功签发 JWT。

    统一失败语义：任何凭据不匹配（含账号不存在、停用）均返回 401 + 30012。
    """
    username = body.username.strip()
    password = body.password

    # 密码字节长度校验：超 72 字节直接拒绝，不进入 bcrypt（契约/设计约束）。
    if password_byte_length(password) > BCRYPT_MAX_BYTES:
        raise ApiError(10002, "密码过长", http_status=422)

    if not DB_READY:
        # 数据库未就绪：这是系统级故障（非账号认证失败），如实返回 500 + 10500，
        # 不冒充"账号或密码错误"（避免误导客户端、也不冒充登录成功）。
        raise ApiError(10500, "服务暂时不可用", http_status=500)

    # 复用 student_no 作为登录账号（学生学号 / 管理员工号）。
    user = db.query(User).filter(User.student_no == username).first()

    # 账号不存在、密码哈希为空、密码不匹配、账号停用 -> 统一 401 + 30012。
    if (
        user is None
        or not user.password_hash
        or not verify_password(password, user.password_hash)
        or not user.is_active
    ):
        # 不记录密码；仅记录登录失败的用户标识（不含敏感信息）。
        logger.info("login failed for username=%s", username)
        raise ApiError(AUTH_CREDENTIALS_INVALID, "账号或密码错误", http_status=401)

    token, expires_in = create_access_token(user.id)

    # 主角色：仅用于展示，取权限最高者（COLLEGE_ADMIN > VENUE_ADMIN > STUDENT）。
    # 授权判断由后端基于数据库角色集合完成，不依赖此字段。
    role = _primary_role(user)

    data = LoginResponseData(
        token=token,
        expires_in=expires_in,
        user={"id": user.id, "student_no": user.student_no, "name": user.name, "role": role},
    )
    logger.info("login success user_id=%s", user.id)
    return ok(data.model_dump())


def _primary_role(user: User) -> str:
    """返回主角色（仅展示用），优先级 COLLEGE_ADMIN > VENUE_ADMIN > STUDENT。"""
    roles = {ur.role for ur in user.roles}
    for candidate in ("COLLEGE_ADMIN", "VENUE_ADMIN", "STUDENT"):
        if candidate in roles:
            return candidate
    # 无任何角色时默认 STUDENT（避免返回空；实际无角色用户不应存在）。
    return "STUDENT"
