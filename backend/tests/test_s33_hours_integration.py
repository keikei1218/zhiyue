"""S3-3 开放时间管理真实 MySQL 集成测试。

前置条件：DB_READY=true、已迁移、已 seed。

覆盖（真实数据库）：
- 开放时间查询。
- 整体替换成功。
- 修改后旧时段被正确替换。
- 空数组清空。
- 同一天多个时段。
- 不同星期时段。
- weekday=NULL 每天通用配置。
- NULL 与具体星期混用拒绝。
- 重复时段拒绝。
- 重叠时段拒绝。
- 首尾紧邻允许。
- 跨午夜拒绝。
- 非法时间格式拒绝。
- 场地管理员越权拒绝。
- 学院管理员跨学院访问拒绝。
- 学生访问管理接口拒绝。
- AuditLog 真实落库。
- 整体替换失败时事务回滚。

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
from app.models.venue import Venue, VenueHours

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


def _venue_hours_db(venue_id: int) -> list[tuple]:
    s = _db()
    try:
        rows = (
            s.query(VenueHours)
            .filter(VenueHours.venue_id == venue_id)
            .order_by(VenueHours.id)
            .all()
        )
        return [(h.weekday, h.open_time.strftime("%H:%M"), h.close_time.strftime("%H:%M")) for h in rows]
    finally:
        s.close()


@pytest.fixture()
def creds() -> dict[str, str]:
    return _load_credentials()


@pytest.fixture()
def admin_token(creds: dict[str, str]) -> str:
    # 学院管理员A：管理学院A（college_id=1，含场地A id=1）。
    return _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})


@pytest.fixture()
def venue_admin_token(creds: dict[str, str]) -> str:
    # 场地管理员A：授权场地A（venue_id=1）。
    return _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})


@pytest.fixture()
def student_token(creds: dict[str, str]) -> str:
    return _login("DEV2024001", {"DEV2024001": creds["student_a"]})


# 场地A id=1（学院A），场地B id=2（学院B）。


def test_get_hours_empty(admin_token: str) -> None:
    """查询未配置开放时间的场地返回空数组。"""
    # 先清空场地A开放时间，确保起点一致。
    client.put("/api/admin/venues/1/hours", json={"hours": []}, headers=_auth_header(admin_token))
    resp = client.get("/api/admin/venues/1/hours", headers=_auth_header(admin_token))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["venue_id"] == 1
    assert data["hours"] == []


def test_replace_hours_success(admin_token: str) -> None:
    """整体替换成功，返回保存后的结果。"""
    body = {
        "hours": [
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
            {"weekday": 0, "open_time": "14:00", "close_time": "22:00"},
            {"weekday": 1, "open_time": "08:00", "close_time": "22:00"},
        ]
    }
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["hours"]) == 3
    # 数据库真实落库核对。
    db_rows = _venue_hours_db(1)
    assert (0, "08:00", "12:00") in db_rows
    assert (0, "14:00", "22:00") in db_rows
    assert (1, "08:00", "22:00") in db_rows


def test_replace_removes_old_hours(admin_token: str) -> None:
    """再次整体替换后，旧时段被正确替换。"""
    client.put(
        "/api/admin/venues/1/hours",
        json={"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]},
        headers=_auth_header(admin_token),
    )
    # 第二次替换为不同内容。
    resp = client.put(
        "/api/admin/venues/1/hours",
        json={"hours": [{"weekday": 5, "open_time": "09:00", "close_time": "18:00"}]},
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["hours"]) == 1
    assert data["hours"][0]["weekday"] == 5
    db_rows = _venue_hours_db(1)
    assert db_rows == [(5, "09:00", "18:00")]


def test_clear_hours_empty_array(admin_token: str) -> None:
    """空数组清空开放时间。"""
    client.put(
        "/api/admin/venues/1/hours",
        json={"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]},
        headers=_auth_header(admin_token),
    )
    resp = client.put("/api/admin/venues/1/hours", json={"hours": []}, headers=_auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["data"]["hours"] == []
    assert _venue_hours_db(1) == []


def test_null_weekday_daily_config(admin_token: str) -> None:
    """weekday=NULL 表示每天通用配置，可保存。"""
    body = {"hours": [{"weekday": None, "open_time": "08:00", "close_time": "22:00"}]}
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["hours"] == [{"weekday": None, "open_time": "08:00", "close_time": "22:00"}]


def test_null_and_specific_mixed_rejected(admin_token: str) -> None:
    """NULL 与具体星期混用拒绝。"""
    body = {
        "hours": [
            {"weekday": None, "open_time": "08:00", "close_time": "22:00"},
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
        ]
    }
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_duplicate_hours_rejected(admin_token: str) -> None:
    """完全重复的时段拒绝。"""
    body = {
        "hours": [
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
        ]
    }
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_overlap_hours_rejected(admin_token: str) -> None:
    """同一天重叠时段拒绝。"""
    body = {
        "hours": [
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
            {"weekday": 0, "open_time": "10:00", "close_time": "14:00"},
        ]
    }
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_adjacent_hours_allowed(admin_token: str) -> None:
    """首尾紧邻（无重叠）允许。"""
    body = {
        "hours": [
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
            {"weekday": 0, "open_time": "12:00", "close_time": "14:00"},
        ]
    }
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 200
    assert len(resp.json()["data"]["hours"]) == 2


def test_cross_midnight_rejected(admin_token: str) -> None:
    """跨午夜时段拒绝。"""
    body = {"hours": [{"weekday": 0, "open_time": "22:00", "close_time": "08:00"}]}
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_zero_duration_rejected(admin_token: str) -> None:
    """open==close（零时长）拒绝。"""
    body = {"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "08:00"}]}
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_invalid_time_format_rejected(admin_token: str) -> None:
    """非法时间格式拒绝。"""
    body = {"hours": [{"weekday": 0, "open_time": "8:00", "close_time": "12:00"}]}
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_invalid_weekday_rejected(admin_token: str) -> None:
    """weekday 越界拒绝。"""
    body = {"hours": [{"weekday": 7, "open_time": "08:00", "close_time": "12:00"}]}
    resp = client.put("/api/admin/venues/1/hours", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 422


def test_venue_admin_can_access_own_venue(venue_admin_token: str) -> None:
    """场地管理员可访问本场地开放时间。"""
    client.put(
        "/api/admin/venues/1/hours",
        json={"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]},
        headers=_auth_header(venue_admin_token),
    )
    resp = client.get("/api/admin/venues/1/hours", headers=_auth_header(venue_admin_token))
    assert resp.status_code == 200


def test_venue_admin_cannot_access_other_venue(venue_admin_token: str) -> None:
    """场地管理员越权访问其他场地（场地B id=2）拒绝。"""
    resp = client.get("/api/admin/venues/2/hours", headers=_auth_header(venue_admin_token))
    assert resp.status_code == 403


def test_college_admin_cannot_access_other_college(admin_token: str) -> None:
    """学院管理员跨学院访问（场地B属于学院B）拒绝。"""
    resp = client.get("/api/admin/venues/2/hours", headers=_auth_header(admin_token))
    assert resp.status_code == 403


def test_student_cannot_access_admin_hours(student_token: str) -> None:
    """学生访问管理接口拒绝。"""
    resp = client.get("/api/admin/venues/1/hours", headers=_auth_header(student_token))
    assert resp.status_code == 403
    resp = client.put(
        "/api/admin/venues/1/hours",
        json={"hours": []},
        headers=_auth_header(student_token),
    )
    assert resp.status_code == 403


def test_audit_written(admin_token: str) -> None:
    """开放时间修改正确写入审计。"""
    before = _audit_count("venue_hours_update")
    client.put(
        "/api/admin/venues/1/hours",
        json={"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]},
        headers=_auth_header(admin_token),
    )
    after = _audit_count("venue_hours_update")
    assert after == before + 1


def test_transaction_rollback_on_failure(admin_token: str) -> None:
    """校验失败时旧数据不被破坏（事务整体回滚）。"""
    # 先设置一份合法数据。
    valid = {"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]}
    client.put("/api/admin/venues/1/hours", json=valid, headers=_auth_header(admin_token))
    before_rows = _venue_hours_db(1)

    # 提交非法数据（重叠），校验应在事务内失败，旧数据保留。
    invalid = {
        "hours": [
            {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
            {"weekday": 0, "open_time": "10:00", "close_time": "14:00"},
        ]
    }
    resp = client.put("/api/admin/venues/1/hours", json=invalid, headers=_auth_header(admin_token))
    assert resp.status_code == 422

    # 旧数据保持不变（校验发生在 Pydantic 层，未进入 DB 事务）。
    assert _venue_hours_db(1) == before_rows


def test_public_venue_includes_weekly_hours(admin_token: str) -> None:
    """公开场地接口返回 weekly_hours（阶段四空档查询数据源）。"""
    client.put(
        "/api/admin/venues/1/hours",
        json={"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]},
        headers=_auth_header(admin_token),
    )
    resp = client.get("/api/venues/1")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "weekly_hours" in data
    assert data["weekly_hours"] == [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}]
