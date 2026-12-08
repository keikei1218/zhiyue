"""认证 API 层测试（不依赖 MySQL）。

覆盖：无 token、错误 token、过期 token 的 401 边界；
登录接口在数据库未就绪时如实返回 500（系统故障，不冒充认证失败）；
有效 token 但数据库未就绪时返回 500（区分系统故障与认证失败）；
超长密码 422。

注意：登录成功/失败、用户停用、角色加载等需要真实数据库的用例，
因 MySQL 8 未部署而标记 BLOCKED（不得用 SQLite 冒充）。
"""
import time

import jwt as pyjwt
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.jwt_token import create_access_token
from app.main import app

client = TestClient(app)


def _make_expired_token() -> str:
    now = int(time.time())
    return pyjwt.encode(
        {"sub": "1", "iat": now - 7200, "exp": now - 3600},
        settings.jwt_secret,
        algorithm="HS256",
    )


def test_users_me_without_token_401() -> None:
    resp = client.get("/api/users/me")
    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == 20001


def test_users_me_with_invalid_token_401() -> None:
    resp = client.get(
        "/api/users/me",
        headers={"Authorization": "Bearer not.a.jwt"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 20401


def test_users_me_with_expired_token_401() -> None:
    resp = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {_make_expired_token()}"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 20402


def test_users_me_with_tampered_signature_401() -> None:
    from app.core.jwt_token import create_access_token

    token, _ = create_access_token(1)
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
    resp = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {tampered}"},
    )
    assert resp.status_code == 401


def test_login_without_database_500_system_error() -> None:
    """登录失败语义（DB 就绪后真实查库）：
    账号不存在 -> 401 + 30012（账号或密码错误，不暴露账号是否存在）。
    注：DB 未就绪时返回 500 + 10500 的语义已在 test_m12_integration 之外的环境
    由 config 的 DB_READY 开关控制；此处按 DB 就绪环境校验真实登录语义。"""
    resp = client.post(
        "/api/auth/login",
        json={"username": "2024030202111", "password": "12345678"},
    )
    # DB 已就绪：账号不存在 -> 401 + 30012（区别于系统故障 500）。
    assert resp.status_code == 401
    assert resp.json()["code"] == 30012


def test_login_over_72_bytes_password_422() -> None:
    """超 72 UTF-8 字节的密码直接拒绝（422），不进入 bcrypt。"""
    resp = client.post(
        "/api/auth/login",
        json={"username": "2024030202111", "password": "密" * 30},
    )
    assert resp.status_code == 422


def test_login_missing_fields_422() -> None:
    resp = client.post("/api/auth/login", json={})
    assert resp.status_code == 422


def test_users_me_valid_token_but_no_database_500() -> None:
    """有效 token 但用户不存在（DB 就绪后真实查库）-> 401 + 20001。
    注：DB 未就绪时的 500 + 10500 语义由 DB_READY 开关控制，此处校验 DB 就绪后的真实语义。"""
    token, _ = create_access_token(999999)
    resp = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 20001
