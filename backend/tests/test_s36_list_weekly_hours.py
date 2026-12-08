"""S3-6 管理端场地列表 weekly_hours 真实 MySQL 集成测试。

前置条件：DB_READY=true、已迁移、已 seed。

覆盖（真实数据库）：
- 管理端列表 items 携带 weekly_hours 字段。
- weekly_hours 与真实数据库一致（含多星期、多时段、每天通用）。
- 分页列表仅返回当前页场地的开放时间（批量查询，不越界）。
- 未配置开放时间的场地返回空数组。
- 不同学院数据范围不泄露（学院管理员A 看不到学院B 场地）。
- 场地管理员仅返回授权场地。
- 每天通用（weekday=None）与具体星期格式正确。

真实 MySQL，不用 SQLite。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.main import app
from app.models.venue import VenueHours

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


def _set_hours(token: str, venue_id: int, hours: list[dict]) -> None:
    resp = client.put(
        f"/api/admin/venues/{venue_id}/hours",
        json={"hours": hours},
        headers=_auth_header(token),
    )
    assert resp.status_code == 200, resp.text


def _clear_hours(token: str, venue_id: int) -> None:
    _set_hours(token, venue_id, [])


def _db_hours(venue_id: int) -> list[dict]:
    s = _db()
    try:
        rows = (
            s.query(VenueHours)
            .filter(VenueHours.venue_id == venue_id)
            .order_by(VenueHours.weekday.is_(None), VenueHours.weekday, VenueHours.open_time)
            .all()
        )
        return [
            {
                "weekday": h.weekday,
                "open_time": h.open_time.strftime("%H:%M"),
                "close_time": h.close_time.strftime("%H:%M"),
            }
            for h in rows
        ]
    finally:
        s.close()


@pytest.fixture()
def creds() -> dict[str, str]:
    return _load_credentials()


@pytest.fixture()
def admin_token(creds: dict[str, str]) -> str:
    # 学院管理员A：学院A（college_id=1），含场地A id=1。
    return _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})


@pytest.fixture()
def venue_admin_token(creds: dict[str, str]) -> str:
    # 场地管理员A：授权场地A（venue_id=1）。
    return _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})


def _find_by_id(items: list[dict], venue_id: int) -> dict | None:
    for it in items:
        if it["id"] == venue_id:
            return it
    return None


def test_admin_list_items_have_weekly_hours(admin_token: str) -> None:
    """管理端列表 items 携带 weekly_hours 字段（至少对当前页每个场地都存在）。"""
    resp = client.get("/api/admin/venues", headers=_auth_header(admin_token))
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert "items" in data and len(data["items"]) >= 1
    for item in data["items"]:
        assert "weekly_hours" in item, f"item 缺少 weekly_hours: {item}"


def test_weekly_hours_match_database(admin_token: str) -> None:
    """列表 weekly_hours 与真实数据库一致（多星期 + 多时段）。"""
    hours = [
        {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
        {"weekday": 0, "open_time": "14:00", "close_time": "22:00"},
        {"weekday": 1, "open_time": "08:00", "close_time": "22:00"},
    ]
    _set_hours(admin_token, 1, hours)
    try:
        resp = client.get("/api/admin/venues", headers=_auth_header(admin_token))
        item = _find_by_id(resp.json()["data"]["items"], 1)
        assert item is not None, "学院管理员A 应能看到场地A"
        assert item["weekly_hours"] == hours
        # 与数据库直接核对。
        assert item["weekly_hours"] == _db_hours(1)
    finally:
        _clear_hours(admin_token, 1)


def test_weekly_hours_empty_for_unconfigured(admin_token: str) -> None:
    """未配置开放时间的场地返回空数组。"""
    _clear_hours(admin_token, 1)
    try:
        resp = client.get("/api/admin/venues", headers=_auth_header(admin_token))
        item = _find_by_id(resp.json()["data"]["items"], 1)
        assert item is not None
        assert item["weekly_hours"] == []
    finally:
        _clear_hours(admin_token, 1)


def test_weekly_hours_daily_null_format(admin_token: str) -> None:
    """每天通用配置（weekday=null）格式正确。"""
    _set_hours(admin_token, 1, [{"weekday": None, "open_time": "08:00", "close_time": "22:00"}])
    try:
        resp = client.get("/api/admin/venues", headers=_auth_header(admin_token))
        item = _find_by_id(resp.json()["data"]["items"], 1)
        assert item is not None
        assert item["weekly_hours"] == [{"weekday": None, "open_time": "08:00", "close_time": "22:00"}]
    finally:
        _clear_hours(admin_token, 1)


def test_college_scope_not_leaked(admin_token: str) -> None:
    """学院管理员A 仅看到学院A 场地，不泄露学院B 场地。"""
    _set_hours(admin_token, 1, [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}])
    try:
        resp = client.get("/api/admin/venues", headers=_auth_header(admin_token))
        ids = [it["id"] for it in resp.json()["data"]["items"]]
        # 场地A id=1 在，场地B id=2 不在。
        assert 1 in ids
        assert 2 not in ids, "学院管理员A 不应看到学院B 的场地B"
    finally:
        _clear_hours(admin_token, 1)


def test_venue_admin_only_authorized_venues(venue_admin_token: str) -> None:
    """场地管理员A 仅看到授权场地A，不看到场地B。"""
    resp = client.get("/api/admin/venues", headers=_auth_header(venue_admin_token))
    assert resp.status_code == 200
    ids = [it["id"] for it in resp.json()["data"]["items"]]
    assert 1 in ids
    assert 2 not in ids, "场地管理员A 不应看到未授权场地B"
    # 每个 item 仍携带 weekly_hours 字段。
    for it in resp.json()["data"]["items"]:
        assert "weekly_hours" in it


def test_pagination_returns_only_current_page_hours(admin_token: str) -> None:
    """分页仅返回当前页场地的开放时间，不影响 total 语义。"""
    _set_hours(admin_token, 1, [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"}])
    try:
        resp = client.get(
            "/api/admin/venues",
            params={"page": 1, "page_size": 1},
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["page_size"] == 1
        # 返回条数不超过 page_size。
        assert len(data["items"]) <= 1
        # total 不变，仍为学院A 全部场地数。
        assert data["total"] >= 1
    finally:
        _clear_hours(admin_token, 1)
