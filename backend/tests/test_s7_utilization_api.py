"""管理端场地利用率统计接口测试（S7-F）。

覆盖（单元 mock + 纯函数 + 真实 MySQL 集成）：
1. 未登录访问被拒绝（401）。
2. 学生访问被拒绝（403）。
3. 学院管理员查询本学院。
4. 学院管理员跨学院查询（数据范围过滤）。
5. 场地管理员查询授权场地。
6. 场地管理员查询未授权场地（403）。
7. 指定 venue_id 查询。
8. 日期范围校验（start > end -> 422）。
9. 无预约记录（utilization=0）。
10. 无开放规则（utilization=0，不除零）。
11. 分母为零（utilization=0）。
12. 已取消/已拒绝/爽约不计入分子。
13. 有效预约正确计算。
14. 跨日期预约。
15. 跨统计周期预约（只计交集）。
16. 预约与开放时间只计算交集。
17. 多条开放规则不重复累计。

约定：
- 集成测试用真实 MySQL，测试数据带 ``S7UTIL_`` 独立标识，按 ID 精确清理；
- 不删除历史审计记录、不触碰阶段五/六数据。
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import admin_stats
from app.api.admin_stats import _require_admin
from app.core.codes import Code
from app.core.responses import ApiError
from app.main import app
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_REJECTED,
)
from app.models.user import User
from app.models.venue import Venue, VenueHours
from app.services.utilization_service import (
    compute_venue_utilization,
    open_minutes_in_range,
)

from unittest import mock

from tests._test_accounts import (
    COLLEGE_ADMIN,
    STUDENT_A,
    STUDENT_B,
    VENUE_ADMIN,
    load_test_credentials,
)

client = TestClient(app)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _login(username: str, creds: dict[str, str]) -> str:
    resp = client.post(
        "/api/auth/login", json={"username": username, "password": creds[username]}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_user(user_id=3, college_id=1, name="管理员", roles=None):
    u = mock.Mock()
    u.id = user_id
    u.college_id = college_id
    u.name = name
    u.roles = roles if roles is not None else []
    return u


def _h(weekday, open_h, open_m, close_h, close_m):
    """构造 VenueHours 轻量对象（仅计算所需字段）。"""
    h = mock.Mock()
    h.weekday = weekday
    h.open_time = time(open_h, open_m)
    h.close_time = time(close_h, close_m)
    return h


def _b(status, start_at, end_at):
    """构造 Booking 轻量对象（仅计算所需字段）。"""
    b = mock.Mock()
    b.status = status
    b.start_at = start_at
    b.end_at = end_at
    return b


# ---------------------------------------------------------------------------
# 单元测试：权限校验
# ---------------------------------------------------------------------------

def test_require_admin_rejects_student():
    student = _make_user(user_id=1, college_id=1, roles=[mock.Mock(role="STUDENT", venue_id=None)])
    with pytest.raises(ApiError) as exc:
        _require_admin(student)
    assert exc.value.code == Code.FORBIDDEN
    assert exc.value.http_status == 403


def test_require_admin_allows_college_admin():
    admin = _make_user(user_id=3, college_id=1, roles=[mock.Mock(role="COLLEGE_ADMIN", venue_id=None)])
    _require_admin(admin)  # 不应抛异常


def test_require_admin_allows_venue_admin():
    admin = _make_user(user_id=4, college_id=1, roles=[mock.Mock(role="VENUE_ADMIN", venue_id=1)])
    _require_admin(admin)  # 不应抛异常


# ---------------------------------------------------------------------------
# 单元测试：纯函数计算口径
# ---------------------------------------------------------------------------

def test_open_minutes_merges_overlap():
    """同一天多条重叠开放规则不重复累计。"""
    hours = [
        _h(None, 9, 0, 12, 0),   # 09:00-12:00
        _h(None, 11, 0, 14, 0),  # 11:00-14:00 重叠
    ]
    # 合并后 09:00-14:00 = 5 小时 = 300 分钟。
    assert open_minutes_in_range(hours, date(2026, 11, 2), date(2026, 11, 2)) == 300


def test_open_minutes_specific_weekday_priority():
    """具体星期配置优先于通用配置。"""
    hours = [
        _h(None, 9, 0, 12, 0),   # 每天通用 09:00-12:00
        _h(0, 9, 0, 18, 0),      # 周一具体 09:00-18:00
    ]
    # 2026-11-02 是周一 -> 用具体配置 09:00-18:00 = 540 分钟。
    assert open_minutes_in_range(hours, date(2026, 11, 2), date(2026, 11, 2)) == 540


def test_open_minutes_no_rules_zero():
    assert open_minutes_in_range([], date(2026, 11, 2), date(2026, 11, 2)) == 0


def test_open_minutes_skips_invalid_rule():
    """close <= open 的规则跳过，不产生负值。"""
    hours = [_h(None, 18, 0, 8, 0)]  # 18:00-08:00 跨天/无效
    assert open_minutes_in_range(hours, date(2026, 11, 2), date(2026, 11, 2)) == 0


def test_utilization_effective_status_only():
    """已取消/拒绝/爽约不计入分子。"""
    venue = mock.Mock()
    venue.display_name = "X"
    venue.name = "X"
    day = date(2026, 11, 2)
    hours = [_h(None, 9, 0, 12, 0)]  # 180 分钟开放
    base = datetime(2026, 11, 2, 9, 0)
    # 有效预约 60 分钟 + 取消/拒绝/爽约各 60 分钟（不计入）。
    bookings = [
        _b(BOOKING_STATUS_COMPLETED, base, base + timedelta(minutes=60)),
        _b(BOOKING_STATUS_CANCELLED, base, base + timedelta(minutes=60)),
        _b(BOOKING_STATUS_REJECTED, base, base + timedelta(minutes=60)),
        _b(BOOKING_STATUS_NO_SHOW, base, base + timedelta(minutes=60)),
    ]
    util, booked, open_min = compute_venue_utilization(venue, hours, bookings, day, day)
    assert open_min == 180
    assert booked == 60
    assert util == pytest.approx(60 / 180, abs=1e-4)


def test_utilization_zero_open_no_division():
    """无开放规则时 utilization=0，不除零。"""
    venue = mock.Mock()
    venue.display_name = "X"
    venue.name = "X"
    day = date(2026, 11, 2)
    bookings = [
        _b(BOOKING_STATUS_COMPLETED, datetime(2026, 11, 2, 9, 0), datetime(2026, 11, 2, 10, 0))
    ]
    util, booked, open_min = compute_venue_utilization(venue, [], bookings, day, day)
    assert open_min == 0
    assert util == 0.0


def test_utilization_clamp_to_open():
    """预约超出开放时间的部分不计入。"""
    venue = mock.Mock()
    venue.display_name = "X"
    venue.name = "X"
    day = date(2026, 11, 2)
    hours = [_h(None, 9, 0, 12, 0)]  # 09:00-12:00 = 180 分钟
    # 预约 08:00-10:00，只计 09:00-10:00 = 60 分钟。
    bookings = [
        _b(BOOKING_STATUS_COMPLETED, datetime(2026, 11, 2, 8, 0), datetime(2026, 11, 2, 10, 0))
    ]
    util, booked, open_min = compute_venue_utilization(venue, hours, bookings, day, day)
    assert open_min == 180
    assert booked == 60


def test_utilization_cross_day_booking():
    """跨日期预约：分子按与开放时段相交累加。"""
    venue = mock.Mock()
    venue.display_name = "X"
    venue.name = "X"
    start = date(2026, 11, 2)
    end = date(2026, 11, 3)
    hours = [_h(None, 0, 0, 23, 59)]  # 每天 00:00-23:59（1439 分钟/天）
    # 预约 11-02 22:00 - 11-03 02:00（跨天），全程在开放时间内。
    bookings = [
        _b(BOOKING_STATUS_COMPLETED, datetime(2026, 11, 2, 22, 0), datetime(2026, 11, 3, 2, 0))
    ]
    util, booked, open_min = compute_venue_utilization(venue, hours, bookings, start, end)
    # 11-02 22:00-23:59 = 119 分钟 + 11-03 00:00-02:00 = 120 分钟 = 239 分钟。
    assert booked == 239
    assert open_min == 1439 * 2  # 两天各 1439 分钟


def test_utilization_cross_period_clamp():
    """跨统计周期预约只计与周期相交部分。"""
    venue = mock.Mock()
    venue.display_name = "X"
    venue.name = "X"
    start = date(2026, 11, 2)
    end = date(2026, 11, 2)  # 只统计 11-02
    hours = [_h(None, 0, 0, 23, 59)]
    # 预约 11-01 23:00 - 11-02 01:00，与 11-02 相交 1 小时。
    bookings = [
        _b(BOOKING_STATUS_COMPLETED, datetime(2026, 11, 1, 23, 0), datetime(2026, 11, 2, 1, 0))
    ]
    util, booked, open_min = compute_venue_utilization(venue, hours, bookings, start, end)
    assert booked == 60


# ---------------------------------------------------------------------------
# 集成测试（真实 MySQL）
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tokens(creds):
    student = _login(STUDENT_A, creds)
    student_b = _login(STUDENT_B, creds)
    admin = _login(COLLEGE_ADMIN, creds)
    venue_admin = _login(VENUE_ADMIN, creds)
    return {
        "student": student,
        "student_b": student_b,
        "admin": admin,
        "venue_admin": venue_admin,
    }


def test_requires_login():
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-01&end_date=2026-11-30"
    )
    assert resp.status_code == 401


def test_student_forbidden(tokens):
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-01&end_date=2026-11-30",
        headers=_auth(tokens["student"]),
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == Code.FORBIDDEN


def test_college_admin_ok(tokens):
    """学院管理员查询本学院：返回统一结构。"""
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-01&end_date=2026-11-30",
        headers=_auth(tokens["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "utilization" in data
    assert "total_booked_minutes" in data
    assert "total_open_minutes" in data
    assert "by_venue" in data


def test_date_range_validation(tokens):
    """start > end 返回 422。"""
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-30&end_date=2026-11-01",
        headers=_auth(tokens["admin"]),
    )
    assert resp.status_code == 422


def test_venue_admin_unauthorized_venue(tokens):
    """场地管理员查询未授权场地返回 403。"""
    # 用学院B学生（college 2）的场地，场地管理员只授权了 venue 1（college 1）。
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-01&end_date=2026-11-30&venue_id=99999999",
        headers=_auth(tokens["venue_admin"]),
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 集成测试：真实 MySQL 数据范围与计算（独立标识 S7UTIL_，按 ID 精确清理）
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def util_ctx():
    """构造独立测试场地+开放时间+预约，返回 ID 用于清理与断言。"""
    from app.core.database import get_session_factory

    session = get_session_factory()()
    created_venue_ids = []
    created_hours_ids = []
    created_booking_ids = []
    try:
        # 动态获取 PTEST 测试账号 id（不再硬编码开发库的固定 id）。
        # ensure_test_accounts 在会话级 fixture 中已创建/初始化 PTEST_* 账号，
        # 这里按 student_no 反查真实 id，兼容全新测试库（id 从 1 起）。
        from app.models.user import User

        stu_a = session.query(User).filter(User.student_no == STUDENT_A).first()
        stu_b = session.query(User).filter(User.student_no == STUDENT_B).first()
        if stu_a is None or stu_b is None:
            raise RuntimeError(
                "PTEST 测试账号未就绪，请确认 conftest 的 test_accounts_ready 已执行"
            )

        # college 1 场地（授权给 VENUE_ADMIN 测试，非 venue 1 但同学院）
        v1 = Venue(
            name="S7UTIL_COLLEGE1", status="ENABLED", college_id=1,
            capacity=10, publication_status="PUBLISHED",
        )
        session.add(v1)
        session.flush()
        created_venue_ids.append(v1.id)
        h1 = VenueHours(venue_id=v1.id, weekday=None, open_time=time(9, 0), close_time=time(12, 0))
        session.add(h1)
        session.flush()
        created_hours_ids.append(h1.id)

        # college 2 场地（用于跨学院/跨场地数据范围测试）
        v2 = Venue(
            name="S7UTIL_COLLEGE2", status="ENABLED", college_id=2,
            capacity=10, publication_status="PUBLISHED",
        )
        session.add(v2)
        session.flush()
        created_venue_ids.append(v2.id)
        h2 = VenueHours(venue_id=v2.id, weekday=None, open_time=time(9, 0), close_time=time(12, 0))
        session.add(h2)
        session.flush()
        created_hours_ids.append(h2.id)

        # college 1 场地：一条 60 分钟有效预约（09:00-10:00）。
        b1 = Booking(
            booking_no="S7UTIL_B1",
            venue_id=v1.id,
            user_id=stu_a.id,
            start_at=datetime(2026, 11, 2, 9, 0),
            end_at=datetime(2026, 11, 2, 10, 0),
            status=BOOKING_STATUS_COMPLETED,
        )
        session.add(b1)
        session.flush()
        created_booking_ids.append(b1.id)

        # college 2 场地：一条 120 分钟有效预约（09:00-11:00）。
        b2 = Booking(
            booking_no="S7UTIL_B2",
            venue_id=v2.id,
            user_id=stu_b.id,
            start_at=datetime(2026, 11, 2, 9, 0),
            end_at=datetime(2026, 11, 2, 11, 0),
            status=BOOKING_STATUS_COMPLETED,
        )
        session.add(b2)
        session.flush()
        created_booking_ids.append(b2.id)

        session.commit()
        return {
            "v1": v1.id,
            "v2": v2.id,
            "venue_ids": created_venue_ids,
            "hours_ids": created_hours_ids,
            "booking_ids": created_booking_ids,
        }
    finally:
        session.close()


@pytest.fixture(scope="module")
def util_cleanup(util_ctx):
    yield util_ctx
    from app.core.database import get_session_factory

    session = get_session_factory()()
    try:
        if util_ctx["booking_ids"]:
            session.query(Booking).filter(
                Booking.id.in_(util_ctx["booking_ids"])
            ).delete(synchronize_session=False)
        if util_ctx["hours_ids"]:
            session.query(VenueHours).filter(
                VenueHours.id.in_(util_ctx["hours_ids"])
            ).delete(synchronize_session=False)
        for vid in util_ctx["venue_ids"]:
            v = session.get(Venue, vid)
            if v is not None:
                session.delete(v)
        session.commit()
    finally:
        session.close()


def test_college_admin_scopes_own_college(tokens, util_cleanup):
    """学院管理员（college 1）只能看到本学院场地，跨学院场地不可见。"""
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-02&end_date=2026-11-02",
        headers=_auth(tokens["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    venue_ids = {item["venue_id"] for item in data["by_venue"]}
    # 本学院场地 v1 可见，跨学院 v2 不可见。
    assert util_cleanup["v1"] in venue_ids
    assert util_cleanup["v2"] not in venue_ids


def test_venue_admin_scopes_authorized_venue(tokens, util_cleanup):
    """场地管理员（授权 venue 1）看不到其他场地（含本学院非授权场地）。"""
    resp = client.get(
        "/api/admin/stats/utilization?start_date=2026-11-02&end_date=2026-11-02",
        headers=_auth(tokens["venue_admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    venue_ids = {item["venue_id"] for item in data["by_venue"]}
    # 场地管理员只授权 venue 1，看不到 S7UTIL 新场地。
    assert util_cleanup["v1"] not in venue_ids
    assert util_cleanup["v2"] not in venue_ids


def test_specific_venue_id_calc(tokens, util_cleanup):
    """指定 venue_id 查询：本学院场地正确计算利用率。"""
    v1 = util_cleanup["v1"]
    resp = client.get(
        f"/api/admin/stats/utilization?start_date=2026-11-02&end_date=2026-11-02&venue_id={v1}",
        headers=_auth(tokens["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    # v1 开放 09:00-12:00 = 180 分钟；预约 09:00-10:00 = 60 分钟。
    assert data["total_open_minutes"] == 180
    assert data["total_booked_minutes"] == 60
    assert data["utilization"] == pytest.approx(60 / 180, abs=1e-4)


def test_no_booking_zero(tokens, util_cleanup):
    """无预约记录时 utilization=0（指定 v1 场地，11-03 该场地无预约）。"""
    v1 = util_cleanup["v1"]
    resp = client.get(
        f"/api/admin/stats/utilization?start_date=2026-11-03&end_date=2026-11-03&venue_id={v1}",
        headers=_auth(tokens["admin"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total_booked_minutes"] == 0
    assert data["utilization"] == 0.0
