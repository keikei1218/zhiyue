"""JWT 签发与验证（无状态、不承载角色/权限）。

安全约束（依据 M1-1 设计 V1.2）：
- Claims 仅包含 sub（用户 ID）、iat、exp、jti。
- 不包含 role、roles、college_id、venue_scopes 等任何授权字段。
- 后端授权以数据库实时角色为准，不信任 token 中的角色信息。
- 密钥从环境变量读取，禁止硬编码。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from app.core.config import settings

# 允许的算法白名单（防止算法混淆攻击）。
_ALLOWED_ALGORITHMS = ["HS256"]


class TokenError(Exception):
    """Token 校验失败（缺失/无效/过期统一由上层映射为 401）。"""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user_id: int) -> tuple[str, int]:
    """签发访问 token，返回 (token, expires_in_seconds)。

    expires_in 对外以秒为单位；exp 基于 access_token_expire_minutes 换算。
    """
    expires_minutes = settings.access_token_expire_minutes
    expires_in = expires_minutes * 60
    now = _now_utc()
    payload: dict[str, Any] = {
        "sub": str(user_id),          # 用户 ID（字符串），唯一权威身份标识
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_token(token: str) -> dict[str, Any]:
    """验证并解码 token，返回 payload；失败抛出 TokenError。

    校验：签名（含算法白名单）、exp 过期、sub 存在。
    """
    from app.core.codes import Code

    if not token:
        raise TokenError(Code.UNAUTHORIZED, "未提供令牌")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=_ALLOWED_ALGORITHMS,
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError:
        raise TokenError(Code.TOKEN_EXPIRED, "令牌已过期") from None
    except jwt.InvalidSignatureError:
        raise TokenError(Code.TOKEN_INVALID, "令牌签名无效") from None
    except jwt.InvalidTokenError:
        raise TokenError(Code.TOKEN_INVALID, "令牌无效") from None

    sub = payload.get("sub")
    if sub is None or not str(sub).strip():
        raise TokenError(Code.TOKEN_INVALID, "令牌缺少主体标识")

    return payload


def extract_user_id(payload: dict[str, Any]) -> int:
    """从 payload 提取用户 ID；非法时抛出 TokenError。"""
    from app.core.codes import Code

    raw = payload.get("sub")
    try:
        return int(str(raw))
    except (TypeError, ValueError):
        raise TokenError(Code.TOKEN_INVALID, "令牌主体标识非法") from None
