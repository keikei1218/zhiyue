"""M1-2 真实 MySQL 集成测试。

前置条件：
- backend/.env 已配置 DB_READY=true，指向本地 MySQL 26.10 的 zhiyue 库。
- 已执行 alembic upgrade head。
- 已执行 scripts/seed_dev.py 写入 DEV 测试数据。

覆盖（真实数据库）：
- 正确账号密码登录成功（返回 token + 主角色）。
- 错误密码登录失败（401 + 30012）。
- 不存在账号登录失败（401 + 30012）。
- 登录成功后 GET /api/users/me 返回真实用户信息与数据库角色。
- 停用账号登录失败（401 + 30012）。
- 停用账号已有 token 访问 /me → 401。

错误码语义（按 deps.py / codes.py / 契约核对，不得臆造）：
- 无 Token     -> 401 + 20001 (Code.UNAUTHORIZED)
- 错误 Token   -> 401 + 20401 (Code.TOKEN_INVALID)
- 过期 Token   -> 401 + 20402 (Code.TOKEN_EXPIRED)
- 登录凭据错误 -> 401 + 30012 (AUTH_CREDENTIALS_INVALID)

注意：本文件使用真实 MySQL，不使用 SQLite；不将 Mock 测试冒充集成测试。
"""
from __future__ import annotations

import time
from pathlib import Path

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_session_factory
from app.main import app
from app.models.user import User

client = TestClient(app)

# Seed 凭据文件（Git 忽略，不打印内容）。
_CRED_FILE = Path(__file__).resolve().parents[1] / ".seed_credentials.txt"


def _load_credentials() -> dict[str, str]:
    if not _CRED_FILE.exists():
        pytest.skip("缺少 .seed_credentials.txt，请先执行 scripts/seed_dev.py")
    creds: dict[str, str] = {}
    for line in _CRED_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            creds[k.strip()] = v.strip()
    return creds


def _db_session() -> Session:
    return get_session_factory()()


def _get_user_by_student_no(student_no: str) -> User | None:
    s = _db_session()
    try:
        return s.query(User).filter(User.student_no == student_no).first()
    finally:
        s.close()


def _make_expired_token(user_id: int) -> str:
    now = int(time.time())
    return pyjwt.encode(
        {"sub": str(user_id), "iat": now - 7200, "exp": now - 3600},
        settings.jwt_secret,
        algorithm="HS256",
    )


# ---- 登录成功 / 失败 ----

def test_login_success_student() -> None:
    creds = _load_credentials()
    resp = client.post(
        "/api/auth/login",
        json={"username": "DEV2024001", "password": creds["student_a"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["token"]
    assert body["data"]["expires_in"] > 0
    assert body["data"]["user"]["student_no"] == "DEV2024001"
    assert body["data"]["user"]["role"] == "STUDENT"


def test_login_success_college_admin_role() -> None:
    creds = _load_credentials()
    resp = client.post(
        "/api/auth/login",
        json={"username": "DEVADMINA", "password": creds["college_admin_a"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["user"]["role"] == "COLLEGE_ADMIN"


def test_login_wrong_password_401_30012() -> None:
    resp = client.post(
        "/api/auth/login",
        json={"username": "DEV2024001", "password": "wrong_password_123"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 30012


def test_login_nonexistent_account_401_30012() -> None:
    resp = client.post(
        "/api/auth/login",
        json={"username": "NO_SUCH_USER_999", "password": "whatever123"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 30012


# ---- /api/users/me ----

def test_users_me_returns_real_user_and_role() -> None:
    creds = _load_credentials()
    login = client.post(
        "/api/auth/login",
        json={"username": "DEV2024001", "password": creds["student_a"]},
    ).json()
    token = login["data"]["token"]

    resp = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["student_no"] == "DEV2024001"
    assert data["name"] == "DEV学生A"
    assert data["role"] == "STUDENT"
    assert data["credit_score"] == 100


def test_users_me_college_admin_role_from_db() -> None:
    creds = _load_credentials()
    login = client.post(
        "/api/auth/login",
        json={"username": "DEVADMINA", "password": creds["college_admin_a"]},
    ).json()
    token = login["data"]["token"]
    resp = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["data"]["role"] == "COLLEGE_ADMIN"


# ---- 无/错/过期 Token 语义 ----

def test_users_me_without_token_401_20001() -> None:
    resp = client.get("/api/users/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == 20001


def test_users_me_with_invalid_token_401_20401() -> None:
    resp = client.get("/api/users/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert resp.status_code == 401
    assert resp.json()["code"] == 20401


def test_users_me_with_expired_token_401_20402() -> None:
    resp = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {_make_expired_token(1)}"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 20402


def test_users_me_with_nonexistent_user_token_401() -> None:
    """有效签名 token 但用户不存在 -> 401（不泄露存在性）。"""
    from app.core.jwt_token import create_access_token

    token, _ = create_access_token(999999)
    resp = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


# ---- 停用账号 ----

def test_suspended_user_cannot_login_and_existing_token_rejected() -> None:
    """停用账号：登录失败(401+30012)，且停用前签发的 token 访问 /me 也失效(401)。

    真实制造停用状态（通过学院管理员调用 suspend 接口），验证后恢复，
    避免污染其他测试。停用后已有 token 的失效依赖 get_current_user 的 is_active 检查。
    """
    creds = _load_credentials()
    admin_token = client.post(
        "/api/auth/login",
        json={"username": "DEVADMINA", "password": creds["college_admin_a"]},
    ).json()["data"]["token"]
    admin_header = {"Authorization": f"Bearer {admin_token}"}

    # 学生 B 先登录取得「停用前」token，用于验证停用后该 token 是否失效。
    pre_login = client.post(
        "/api/auth/login",
        json={"username": "DEV2024002", "password": creds["student_b"]},
    )
    assert pre_login.status_code == 200
    student_b_token = pre_login.json()["data"]["token"]
    # 停用前 token 访问 /me 正常。
    assert client.get("/api/users/me", headers={"Authorization": f"Bearer {student_b_token}"}).status_code == 200

    student_b_id = _get_user_by_student_no("DEV2024002").id

    try:
        # 学院管理员停权学生 B（学生 B 属学院 B，但学院管理员 A 属学院 A，会 404 越界）。
        # 因此改用直接改库方式制造停用状态，仅用于本测试验证「停用后登录/ token 失效」语义。
        s = _db_session()
        try:
            u = s.query(User).filter(User.id == student_b_id).first()
            assert u is not None
            u.is_active = False
            s.commit()
        finally:
            s.close()

        # 1) 停用后登录 -> 401 + 30012（不区分停用/密码错误，避免枚举）。
        resp_login = client.post(
            "/api/auth/login",
            json={"username": "DEV2024002", "password": creds["student_b"]},
        )
        assert resp_login.status_code == 401
        assert resp_login.json()["code"] == 30012

        # 2) 停用前已签发的 token 访问 /me -> 401（is_active 检查生效）。
        resp_me = client.get(
            "/api/users/me", headers={"Authorization": f"Bearer {student_b_token}"}
        )
        assert resp_me.status_code == 401
        assert resp_me.json()["code"] == 20001
    finally:
        # 恢复学生 B 活跃状态，避免污染后续测试。
        s = _db_session()
        try:
            u = s.query(User).filter(User.id == student_b_id).first()
            if u is not None:
                u.is_active = True
                s.commit()
        finally:
            s.close()
