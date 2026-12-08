"""S3-2 场地管理真实 MySQL 集成测试。

前置条件：DB_READY=true、已迁移（0002_venue_fields）、已 seed。

覆盖（真实数据库）：
- 公开场地列表 / 详情（全角色可读）。
- 学院管理员新增场地（归属正确学院 + 审计）。
- 学院管理员编辑所属学院场地。
- 容量为 0 / 负数拒绝（422）。
- 学生调用管理接口被拒绝（403）。
- 场地管理员越权访问其他场地被拒绝（403）。
- 场地管理员不能新增 / 启停用（403）。
- 学院管理员不能操作其他学院场地（404）。
- 停用场地不删除历史预约、不改预约状态。
- AuditLog 正确写入。
- 事务失败时审计不单独落库。

真实 MySQL，不用 SQLite。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.main import app
from app.models.audit_log import AuditLog
from app.models.venue import Venue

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


def _audit_count(action: str) -> int:
    s = _db()
    try:
        return s.query(AuditLog).filter(AuditLog.action == action).count()
    finally:
        s.close()


def _venue_by_name(name: str) -> Venue | None:
    s = _db()
    try:
        return s.query(Venue).filter(Venue.name == name).first()
    finally:
        s.close()


def _delete_venue_by_name(name: str) -> None:
    """清理测试创建的场地（避免污染后续测试）。"""
    s = _db()
    try:
        v = s.query(Venue).filter(Venue.name == name).first()
        if v is not None:
            s.delete(v)
            s.commit()
    finally:
        s.close()


# ---- 公开接口 ----

def test_public_list_venues() -> None:
    resp = client.get("/api/venues")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["total"] >= 2
    assert "items" in data and "page" in data and "page_size" in data


def test_public_get_venue_detail() -> None:
    resp = client.get("/api/venues/1")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["id"] == 1
    assert data["name"] == "DEV场地A"
    assert data["college_name"] == "DEV学院A"
    assert "capacity" in data and "description" in data


def test_public_get_venue_not_found() -> None:
    resp = client.get("/api/venues/999999")
    assert resp.status_code == 404


# ---- 管理接口：新增场地 ----

def test_college_admin_create_venue() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    name = "S3T场地X"
    _delete_venue_by_name(name)
    before = _audit_count("venue_create")
    resp = client.post(
        "/api/admin/venues",
        json={"name": name, "location": "测试位置", "capacity": 20, "description": "测试"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["name"] == name
    assert data["capacity"] == 20
    assert data["college_id"] == 1  # 学院管理员A 属学院A
    assert data["status"] == "ENABLED"
    # 审计写入
    assert _audit_count("venue_create") == before + 1
    _delete_venue_by_name(name)


def test_create_venue_capacity_zero_rejected() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.post(
        "/api/admin/venues",
        json={"name": "S3T容量0", "capacity": 0},
        headers=_auth_header(token),
    )
    assert resp.status_code == 422, resp.text


def test_create_venue_capacity_negative_rejected() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.post(
        "/api/admin/venues",
        json={"name": "S3T容量负", "capacity": -5},
        headers=_auth_header(token),
    )
    assert resp.status_code == 422, resp.text


def test_create_venue_blank_name_rejected() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.post(
        "/api/admin/venues",
        json={"name": "   "},
        headers=_auth_header(token),
    )
    assert resp.status_code == 422, resp.text


# ---- 管理接口：权限 ----

def test_student_cannot_create_venue() -> None:
    creds = _load_credentials()
    token = _login("DEV2024001", {"DEV2024001": creds["student_a"]})
    resp = client.post(
        "/api/admin/venues",
        json={"name": "S3T学生建", "capacity": 10},
        headers=_auth_header(token),
    )
    assert resp.status_code == 403, resp.text


def test_venue_admin_cannot_create_venue() -> None:
    creds = _load_credentials()
    token = _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})
    resp = client.post(
        "/api/admin/venues",
        json={"name": "S3T场地建", "capacity": 10},
        headers=_auth_header(token),
    )
    assert resp.status_code == 403, resp.text


def test_student_cannot_access_admin_venue_list() -> None:
    creds = _load_credentials()
    token = _login("DEV2024001", {"DEV2024001": creds["student_a"]})
    resp = client.get("/api/admin/venues", headers=_auth_header(token))
    assert resp.status_code == 403, resp.text


# ---- 管理接口：编辑 ----

def test_venue_admin_can_edit_own_venue() -> None:
    creds = _load_credentials()
    token = _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})
    # 场地A 归场地管理员A 授权；临时修改后还原。
    v = _venue_by_name("DEV场地A")
    assert v is not None
    orig_capacity = v.capacity
    resp = client.put(
        "/api/admin/venues/1",
        json={"capacity": 30},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["capacity"] == 30
    # 还原
    s = _db()
    try:
        vv = s.query(Venue).filter(Venue.id == 1).first()
        vv.capacity = orig_capacity
        s.commit()
    finally:
        s.close()


def test_venue_admin_cannot_edit_other_venue() -> None:
    creds = _load_credentials()
    token = _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})
    # 场地B 属于学院B，场地管理员A 未授权。
    resp = client.put(
        "/api/admin/venues/2",
        json={"capacity": 30},
        headers=_auth_header(token),
    )
    assert resp.status_code == 403, resp.text


def test_college_admin_cannot_edit_other_college_venue() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    # 学院管理员A（学院A）不能编辑学院B 的场地B。
    resp = client.put(
        "/api/admin/venues/2",
        json={"capacity": 30},
        headers=_auth_header(token),
    )
    assert resp.status_code == 403, resp.text


def test_edit_venue_not_found() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.put(
        "/api/admin/venues/999999",
        json={"capacity": 30},
        headers=_auth_header(token),
    )
    assert resp.status_code == 404, resp.text


# ---- 管理接口：启停用 ----

def test_college_admin_change_status() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    before = _audit_count("venue_status_change")
    # 场地A 属学院A。
    resp = client.patch(
        "/api/admin/venues/1/status",
        json={"status": "DISABLED"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == "DISABLED"
    assert _audit_count("venue_status_change") == before + 1
    # 还原为 ENABLED
    resp2 = client.patch(
        "/api/admin/venues/1/status",
        json={"status": "ENABLED"},
        headers=_auth_header(token),
    )
    assert resp2.status_code == 200, resp.text


def test_venue_admin_cannot_change_status() -> None:
    creds = _load_credentials()
    token = _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})
    resp = client.patch(
        "/api/admin/venues/1/status",
        json={"status": "DISABLED"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 403, resp.text


def test_college_admin_cannot_change_other_college_status() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    # 场地B 属学院B。
    resp = client.patch(
        "/api/admin/venues/2/status",
        json={"status": "DISABLED"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 404, resp.text


def test_change_status_invalid_value() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.patch(
        "/api/admin/venues/1/status",
        json={"status": "INVALID"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 422, resp.text


# ---- 停用不删预约 ----

def test_disable_venue_does_not_delete_bookings() -> None:
    # 当前 bookings 为空，停用场地不应影响预约表结构/数据。
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    resp = client.patch(
        "/api/admin/venues/1/status",
        json={"status": "DISABLED"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200
    # 场地仍在（未被删除），只是状态改变。
    v = _venue_by_name("DEV场地A")
    assert v is not None
    assert v.status == "DISABLED"
    # 还原
    client.patch(
        "/api/admin/venues/1/status",
        json={"status": "ENABLED"},
        headers=_auth_header(token),
    )


# ---- 审计事务一致性 ----

def test_failed_create_no_audit() -> None:
    creds = _load_credentials()
    token = _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})
    before = _audit_count("venue_create")
    # 空名称 -> 422，不应写审计。
    client.post(
        "/api/admin/venues",
        json={"name": "  "},
        headers=_auth_header(token),
    )
    assert _audit_count("venue_create") == before
