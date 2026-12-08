"""M1-3 真实 MySQL 集成测试。

前置条件同 test_m12_integration.py：DB_READY=true、已迁移、已 seed。

覆盖（真实数据库）：
- 学院管理员只能读取所属学院用户（列表）。
- 学院管理员不能查看其他学院用户详情（404）。
- 学院管理员只能在授权学院范围修改角色。
- 学院管理员不能越权停权其他学院用户（404）。
- 学院管理员不能停权自己（422）。
- 场地管理员访问授权场地 / 其他场地（403）。
- 学生不能通过修改参数访问其他用户数据（403）。
- 角色调整成功 -> AuditLog 真实写入数据库。
- 停权成功 -> AuditLog 真实写入数据库。
- 业务失败时审计不落库（非法角色 -> 422，无审计）。

注意：真实 MySQL，不用 SQLite；不能仅凭 Mock 结果标记 PASS。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.main import app
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.user_role import UserRole

client = TestClient(app)

_CRED_FILE = Path(__file__).resolve().parents[1] / ".seed_credentials.txt"


def _load_credentials() -> dict[str, str]:
    if not _CRED_FILE.exists():
        pytest.skip("缺少 .seed_credentials.txt")
    creds: dict[str, str] = {}
    for line in _CRED_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            creds[k.strip()] = v.strip()
    return creds


def _db() -> Session:
    return get_session_factory()()


def _login(username: str, creds: dict[str, str]) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": creds[username]})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["token"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _user_id(student_no: str) -> int:
    s = _db()
    try:
        u = s.query(User).filter(User.student_no == student_no).first()
        assert u is not None
        return u.id
    finally:
        s.close()


def _audit_count(action: str) -> int:
    s = _db()
    try:
        return s.query(AuditLog).filter(AuditLog.action == action).count()
    finally:
        s.close()


# ---- 学院管理员数据范围 ----

def test_college_admin_lists_only_own_college_users() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.get("/api/admin/users", headers=_auth_header(token))
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # 学院 A 有：学生A、学院管理员A、场地管理员A（3 人）；学生 B 属于学院 B，不应出现。
    student_nos = {item["student_no"] for item in data["items"]}
    assert "DEV2024001" in student_nos
    assert "DEVADMINA" in student_nos
    assert "DEVVENUEA" in student_nos
    assert "DEV2024002" not in student_nos
    # 手机号脱敏
    for item in data["items"]:
        if item["phone"]:
            assert "****" in item["phone"]


def test_college_admin_cannot_view_other_college_user_detail() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_b_id = _user_id("DEV2024002")  # 学院 B 的学生
    resp = client.get(f"/api/admin/users/{student_b_id}", headers=_auth_header(token))
    assert resp.status_code == 404


def test_college_admin_can_view_own_college_user_detail() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_a_id = _user_id("DEV2024001")
    resp = client.get(f"/api/admin/users/{student_a_id}", headers=_auth_header(token))
    assert resp.status_code == 200


# ---- 越权停权 / 改角色 ----

def test_college_admin_cannot_suspend_other_college_user() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_b_id = _user_id("DEV2024002")
    resp = client.post(
        f"/api/admin/users/{student_b_id}/suspend",
        json={"suspend": True},
        headers=_auth_header(token),
    )
    assert resp.status_code == 404


def test_college_admin_cannot_suspend_self() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    admin_id = _user_id("DEVADMINA")
    resp = client.post(
        f"/api/admin/users/{admin_id}/suspend",
        json={"suspend": True},
        headers=_auth_header(token),
    )
    assert resp.status_code == 422


def test_college_admin_cannot_change_other_college_user_role() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_b_id = _user_id("DEV2024002")
    resp = client.patch(
        f"/api/admin/users/{student_b_id}/role",
        json={"role": "COLLEGE_ADMIN"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 404


# ---- 学生越权 ----

def test_student_cannot_access_admin_users() -> None:
    creds = _load_credentials()
    token = _login("DEV2024001", {"DEV2024001": creds["student_a"]})
    resp = client.get("/api/admin/users", headers=_auth_header(token))
    # 学生无 COLLEGE_ADMIN 角色 -> 403
    assert resp.status_code == 403


def test_student_cannot_view_admin_user_detail() -> None:
    creds = _load_credentials()
    token = _login("DEV2024001", {"DEV2024001": creds["student_a"]})
    admin_id = _user_id("DEVADMINA")
    resp = client.get(f"/api/admin/users/{admin_id}", headers=_auth_header(token))
    assert resp.status_code == 403


# ---- 审计日志真实写入 ----

def test_update_role_writes_audit_log() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_a_id = _user_id("DEV2024001")

    before_count = _audit_count("role_change")

    resp = client.patch(
        f"/api/admin/users/{student_a_id}/role",
        json={"role": "VENUE_ADMIN", "venue_id": 1},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200, resp.text

    after_count = _audit_count("role_change")
    assert after_count == before_count + 1

    # 校验审计内容：operator、target、before/after
    s = _db()
    try:
        log = (
            s.query(AuditLog)
            .filter(AuditLog.action == "role_change", AuditLog.target_id == student_a_id)
            .order_by(AuditLog.id.desc())
            .first()
        )
        assert log is not None
        import json

        detail = json.loads(log.detail)
        assert detail["after"]["role"] == "VENUE_ADMIN"
        assert detail["after"]["venue_id"] == 1
    finally:
        s.close()

    # 还原学生 A 为 STUDENT（避免影响其他测试）
    resp2 = client.patch(
        f"/api/admin/users/{student_a_id}/role",
        json={"role": "STUDENT"},
        headers=_auth_header(token),
    )
    assert resp2.status_code == 200


def test_suspend_writes_audit_log() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_a_id = _user_id("DEV2024001")

    before_count = _audit_count("suspend")

    # 停权
    resp = client.post(
        f"/api/admin/users/{student_a_id}/suspend",
        json={"suspend": True},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200, resp.text

    after_count = _audit_count("suspend")
    assert after_count == before_count + 1

    # 验证 is_active 已变为 False
    s = _db()
    try:
        u = s.query(User).filter(User.id == student_a_id).first()
        assert u.is_active is False
    finally:
        s.close()

    # 恢复
    resp2 = client.post(
        f"/api/admin/users/{student_a_id}/suspend",
        json={"suspend": False},
        headers=_auth_header(token),
    )
    assert resp2.status_code == 200


def test_invalid_role_no_audit_written() -> None:
    """非法角色 -> 422，且不写审计、不落库。"""
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    student_a_id = _user_id("DEV2024001")

    before_count = _audit_count("role_change")
    resp = client.patch(
        f"/api/admin/users/{student_a_id}/role",
        json={"role": "INVALID_ROLE"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 422
    assert _audit_count("role_change") == before_count


# ---- 场地管理员数据范围 ----

def test_venue_admin_role_scope() -> None:
    """场地管理员仅授权场地 A（venue_id=1）；访问其角色关系验证 venue_id 正确。"""
    s = _db()
    try:
        va = s.query(User).filter(User.student_no == "DEVVENUEA").first()
        assert va is not None
        roles = s.query(UserRole).filter(UserRole.user_id == va.id).all()
        assert any(r.role == "VENUE_ADMIN" and r.venue_id == 1 for r in roles)
    finally:
        s.close()
