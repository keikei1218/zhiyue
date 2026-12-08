"""S3-4 维护窗口管理真实 MySQL 集成测试。

前置条件：DB_READY=true、已迁移、已 seed。

覆盖（真实数据库）：
- 正常创建维护窗口。
- 非法开始/结束时间（start>=end）拒绝。
- 与预约无冲突的维护窗口。
- 与一条/多条预约发生冲突。
- 预约信息正确返回（booking_no/用户/时间/状态）。
- 场地管理员越权访问其他场地拒绝。
- 学院管理员跨学院访问拒绝。
- 学生访问管理接口拒绝。
- AuditLog 正确落库。
- 创建后原有预约状态、积分均未改变（方案 B：不改预约）。

真实 MySQL，不用 SQLite。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.main import app
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.venue import VenueMaintenance

client = TestClient(app)

_CRED_FILE = Path(__file__).resolve().parents[1] / ".seed_credentials.txt"

# 测试预约使用唯一前缀，避免污染。
_TEST_BOOKING_PREFIX = "S34TEST"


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


def _create_booking(
    booking_no: str,
    venue_id: int,
    user_id: int,
    start_at: datetime,
    end_at: datetime,
    status: str = "PENDING_CHECKIN",
) -> int:
    """直接插入一条预约（测试用），返回 id。"""
    s = _db()
    try:
        b = Booking(
            booking_no=booking_no,
            venue_id=venue_id,
            user_id=user_id,
            start_at=start_at,
            end_at=end_at,
            status=status,
        )
        s.add(b)
        s.commit()
        s.refresh(b)
        return b.id
    finally:
        s.close()


def _cleanup_bookings() -> None:
    s = _db()
    try:
        s.query(Booking).filter(Booking.booking_no.like(f"{_TEST_BOOKING_PREFIX}%")).delete()
        s.commit()
    finally:
        s.close()


def _cleanup_maintenance() -> None:
    s = _db()
    try:
        s.query(VenueMaintenance).delete()
        s.commit()
    finally:
        s.close()


@pytest.fixture(autouse=True)
def _clean_state():
    """每个测试前清理测试预约与维护窗口，保证隔离。"""
    _cleanup_bookings()
    _cleanup_maintenance()
    yield
    _cleanup_bookings()
    _cleanup_maintenance()


@pytest.fixture()
def creds() -> dict[str, str]:
    return _load_credentials()


@pytest.fixture()
def admin_token(creds: dict[str, str]) -> str:
    # 学院管理员A：学院A（college_id=1，含场地A id=1）。
    return _login("DEVADMINA", {"DEVADMINA": creds["college_admin_a"]})


@pytest.fixture()
def venue_admin_token(creds: dict[str, str]) -> str:
    # 场地管理员A：授权场地A（venue_id=1）。
    return _login("DEVVENUEA", {"DEVVENUEA": creds["venue_admin_a"]})


@pytest.fixture()
def student_token(creds: dict[str, str]) -> str:
    return _login("DEV2024001", {"DEV2024001": creds["student_a"]})


def _base_time() -> datetime:
    """未来某天 10:00（避免与"过去时间"语义冲突，这里仅测试维护窗口本身）。"""
    return datetime.now().replace(microsecond=0) + timedelta(days=3)


def _payload(start_at: datetime, end_at: datetime, reason: str | None = "设备检修") -> dict:
    return {
        "start_at": start_at.isoformat(),
        "end_at": end_at.isoformat(),
        "reason": reason,
    }


def test_create_maintenance_success(admin_token: str) -> None:
    """正常创建维护窗口，无冲突，affected_count=0。"""
    t = _base_time()
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=2)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["maintenance"]["venue_id"] == 1
    assert data["affected_count"] == 0
    assert data["affected_bookings"] == []


def test_create_maintenance_invalid_time(admin_token: str) -> None:
    """start >= end 拒绝（422）。"""
    t = _base_time()
    # start == end
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 422
    # start > end
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t + timedelta(hours=2), t),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 422


def test_no_conflict_booking(admin_token: str) -> None:
    """维护窗口与预约不重叠时，affected_count=0。"""
    t = _base_time()
    # 预约在维护窗口之前（不重叠）。
    _create_booking(
        f"{_TEST_BOOKING_PREFIX}_NOCONFLICT",
        1, 1, t - timedelta(hours=3), t - timedelta(hours=1),
    )
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=2)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["affected_count"] == 0


def test_single_conflict_booking(admin_token: str) -> None:
    """与一条预约重叠，返回该预约信息。"""
    t = _base_time()
    _create_booking(
        f"{_TEST_BOOKING_PREFIX}_ONE",
        1, 1, t + timedelta(minutes=30), t + timedelta(minutes=90),
    )
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=2)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["affected_count"] == 1
    b = data["affected_bookings"][0]
    assert b["booking_no"] == f"{_TEST_BOOKING_PREFIX}_ONE"
    assert b["user_name"] == "DEV学生A"
    assert b["status"] == "PENDING_CHECKIN"
    assert b["start_at"] == (t + timedelta(minutes=30)).isoformat()
    assert b["end_at"] == (t + timedelta(minutes=90)).isoformat()


def test_multiple_conflict_bookings(admin_token: str) -> None:
    """与多条预约重叠，返回全部受影响预约。"""
    t = _base_time()
    _create_booking(
        f"{_TEST_BOOKING_PREFIX}_A", 1, 1,
        t + timedelta(minutes=10), t + timedelta(minutes=40),
    )
    _create_booking(
        f"{_TEST_BOOKING_PREFIX}_B", 1, 2,
        t + timedelta(minutes=50), t + timedelta(minutes=120),
    )
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=2)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["affected_count"] == 2
    assert {b["booking_no"] for b in data["affected_bookings"]} == {
        f"{_TEST_BOOKING_PREFIX}_A",
        f"{_TEST_BOOKING_PREFIX}_B",
    }


def test_boundary_touch_not_conflict(admin_token: str) -> None:
    """首尾紧邻（预约结束 == 维护开始）不算重叠。"""
    t = _base_time()
    _create_booking(
        f"{_TEST_BOOKING_PREFIX}_EDGE", 1, 1,
        t - timedelta(hours=1), t,  # 恰好在维护开始前结束
    )
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=2)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["affected_count"] == 0


def test_booking_status_unchanged_after_maintenance(admin_token: str) -> None:
    """创建维护窗口后，预约状态与积分均未改变（方案 B）。"""
    t = _base_time()
    bid = _create_booking(
        f"{_TEST_BOOKING_PREFIX}_KEEP", 1, 1,
        t + timedelta(minutes=30), t + timedelta(minutes=90),
        status="PENDING_CHECKIN",
    )
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=2)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 200
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == "PENDING_CHECKIN"
        assert b.credit_deduction in (None, 0)
    finally:
        s.close()


def test_venue_admin_own_venue(venue_admin_token: str) -> None:
    """场地管理员可操作本场地维护窗口。"""
    t = _base_time()
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=1)),
        headers=_auth_header(venue_admin_token),
    )
    assert resp.status_code == 200


def test_venue_admin_other_venue_rejected(venue_admin_token: str) -> None:
    """场地管理员越权访问场地B（id=2）拒绝。"""
    t = _base_time()
    resp = client.post(
        "/api/admin/venues/2/maintenance",
        json=_payload(t, t + timedelta(hours=1)),
        headers=_auth_header(venue_admin_token),
    )
    assert resp.status_code == 403


def test_college_admin_other_college_rejected(admin_token: str) -> None:
    """学院管理员跨学院访问场地B（学院B）拒绝。"""
    t = _base_time()
    resp = client.post(
        "/api/admin/venues/2/maintenance",
        json=_payload(t, t + timedelta(hours=1)),
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 403


def test_student_rejected(student_token: str) -> None:
    """学生访问管理接口拒绝。"""
    t = _base_time()
    resp = client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=1)),
        headers=_auth_header(student_token),
    )
    assert resp.status_code == 403
    resp = client.get("/api/admin/venues/1/maintenance", headers=_auth_header(student_token))
    assert resp.status_code == 403


def test_audit_written(admin_token: str) -> None:
    """维护窗口创建写入审计。"""
    t = _base_time()
    before = _audit_count("venue_maintenance_create")
    client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=1)),
        headers=_auth_header(admin_token),
    )
    after = _audit_count("venue_maintenance_create")
    assert after == before + 1


def test_list_maintenance(admin_token: str) -> None:
    """查询维护窗口记录。"""
    t = _base_time()
    client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t, t + timedelta(hours=1), "检修A"),
        headers=_auth_header(admin_token),
    )
    client.post(
        "/api/admin/venues/1/maintenance",
        json=_payload(t + timedelta(days=1), t + timedelta(days=1, hours=2), "检修B"),
        headers=_auth_header(admin_token),
    )
    resp = client.get("/api/admin/venues/1/maintenance", headers=_auth_header(admin_token))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["venue_id"] == 1
    assert len(data["items"]) == 2
    reasons = {m["reason"] for m in data["items"]}
    assert reasons == {"检修A", "检修B"}


def test_utc_offset_input_normalized_to_beijing(admin_token: str) -> None:
    """S3-7 回归：带 UTC 偏移的输入应换算为北京时间（契约 1.4）。

    缺陷背景：管理端曾用 Date#toISOString() 提交 UTC（如 02:00Z），
    后端原样落库导致维护窗口比管理员选择的时间早 8 小时。
    修复后带时区输入统一 astimezone(Asia/Shanghai) 去 tzinfo 落库。
    """
    body = {
        "start_at": "2026-12-30T02:00:00Z",
        "end_at": "2026-12-30T04:00:00Z",
        "reason": "时区归一化",
    }
    resp = client.post("/api/admin/venues/1/maintenance", json=body, headers=_auth_header(admin_token))
    assert resp.status_code == 200, resp.text
    m = resp.json()["data"]["maintenance"]
    assert m["start_at"] == "2026-12-30T10:00:00", m
    assert m["end_at"] == "2026-12-30T12:00:00", m

    # 数据库落库同样为北京时间（naive）。
    s = _db()
    try:
        row = s.query(VenueMaintenance).filter(VenueMaintenance.reason == "时区归一化").first()
        assert row is not None
        assert row.start_at.strftime("%Y-%m-%dT%H:%M:%S") == "2026-12-30T10:00:00"
        assert row.end_at.strftime("%Y-%m-%dT%H:%M:%S") == "2026-12-30T12:00:00"
    finally:
        s.close()

    # 显式 +08:00 的输入保持墙钟时间不变（不重复换算）。
    body2 = {
        "start_at": "2026-12-31T10:00:00+08:00",
        "end_at": "2026-12-31T11:30:00+08:00",
        "reason": "时区归一化-东八区",
    }
    resp2 = client.post("/api/admin/venues/1/maintenance", json=body2, headers=_auth_header(admin_token))
    assert resp2.status_code == 200, resp2.text
    m2 = resp2.json()["data"]["maintenance"]
    assert m2["start_at"] == "2026-12-31T10:00:00", m2
    assert m2["end_at"] == "2026-12-31T11:30:00", m2
