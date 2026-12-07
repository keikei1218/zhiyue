"""JWT 签发与验证单元测试（不依赖数据库）。

覆盖：签发、验证、过期、签名篡改、sub 篡改、claims 不含角色/权限字段。
"""
import time

import jwt as pyjwt
import pytest

from app.core.config import settings
from app.core.jwt_token import (
    TokenError,
    create_access_token,
    decode_token,
    extract_user_id,
)


def test_create_token_contains_only_identity_claims() -> None:
    token, expires_in = create_access_token(42)
    assert expires_in == settings.access_token_expire_minutes * 60
    payload = pyjwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    # 仅含 sub/iat/exp/jti，不含任何角色/权限字段
    assert set(payload.keys()) == {"sub", "iat", "exp", "jti"}
    assert payload["sub"] == "42"
    assert "role" not in payload
    assert "roles" not in payload
    assert "college_id" not in payload
    assert "venue_scopes" not in payload


def test_decode_and_extract_user_id() -> None:
    token, _ = create_access_token(7)
    payload = decode_token(token)
    assert extract_user_id(payload) == 7


def test_decode_expired_token() -> None:
    token, _ = create_access_token(1)
    # 构造已过期 token（exp 在过去）
    now = int(time.time())
    expired = pyjwt.encode(
        {"sub": "1", "iat": now - 7200, "exp": now - 3600},
        settings.jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(TokenError) as exc:
        decode_token(expired)
    assert exc.value.code == 20402  # TOKEN_EXPIRED


def test_decode_tampered_signature() -> None:
    token, _ = create_access_token(1)
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
    with pytest.raises(TokenError) as exc:
        decode_token(tampered)
    assert exc.value.code == 20401  # TOKEN_INVALID


def test_decode_tampered_sub() -> None:
    """篡改 sub 会导致签名失效（不能通过验证）。"""
    token, _ = create_access_token(1)
    # 直接改 payload 无法做到签名一致；这里验证用错误密钥签的 token 被拒绝。
    forged = pyjwt.encode(
        {"sub": "999", "iat": int(time.time()), "exp": int(time.time()) + 3600},
        "wrong-secret",
        algorithm="HS256",
    )
    with pytest.raises(TokenError) as exc:
        decode_token(forged)
    assert exc.value.code == 20401


def test_decode_empty_token() -> None:
    with pytest.raises(TokenError):
        decode_token("")


def test_decode_malformed_token() -> None:
    with pytest.raises(TokenError) as exc:
        decode_token("not.a.jwt")
    assert exc.value.code == 20401


def test_extract_user_id_invalid() -> None:
    with pytest.raises(TokenError):
        extract_user_id({"sub": "not-a-number"})
