"""S4-4 本人预约列表与详情（真实 MySQL 集成测试）。

前置条件：``DB_READY=true``、已迁移至 0004、MySQL 可连接。

数据保护约定（与 S4-3 一致）：
- 所有测试场地名称带 ``S44T<RUN>`` 前缀，测试用户学号带同一前缀；
- 只清理本模块创建的场地 / 用户 / 预约（按 ID 与前缀精确匹配），
  不使用 TRUNCATE / 全表删除，不影响既有 10004 条预约与 4 个 DEV 账号；
- 测试预约时间固定取「当前 + 2 天」的 08:00-22:00 区间内。

覆盖：
- 列表：登录成功、未登录 401、非学生 403、A/B 数据隔离、分页边界、
  page_size 越界拒绝、七种状态筛选、空列表结构、场地名关联、排序稳定。
- 详情：本人成功、越权（B 读 A）404、不存在 404、特殊规则快照读取。
"""
from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.codes import Code
from app.core.database import get_session_factory
from app.core.jwt_token import create_access_token
from app.core.security import hash_password
from app.core.time_utils import now_shanghai
from app.main import app
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_REJECTED,
    BOOKING_STATUSES,
)
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours

client = TestClient(app)

RUN_ID = "S44T" + datetime.now().strftime("%m%d%H%M%S")


def _db():
    return get_session_factory()()


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _new_user(s, suffix: str, *, role: str = "STUDENT") -> tuple[User, str]:
    student_no = f"{RUN_ID}{suffix}"
    user = User(
        student_no=student_no,
        name=f"测试用户{suffix}",
        password_hash=hash_password("S44test!pass"),
        is_active=True,
    )
    s.add(user)
    s.flush()
    s.add(UserRole(user_id=user.id, role=role))
    s.flush()
    token, _ = create_access_token(user.id)
    return user, token


def _new_venue(s, suffix: str, *, capacity: int | None = 10) -> Venue:
    venue = Venue(name=f"{RUN_ID}_{suffix}", status="ENABLED", capacity=capacity, location="S4-4 自动化测试场地")
    s.add(venue)
    s.flush()
    s.add(VenueHours(venue_id=venue.id, weekday=None, open_time=time(8), close_time=time(22)))
    s.flush()
    return venue


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


@pytest.fixture(scope="module")
def ctx():
    s = _db()
    created_venue_ids: list[int] = []
    created_user_ids: list[int] = []
    created_booking_ids: list[int] = []

    now = now_shanghai()
    day = (now + timedelta(days=2)).date()

    def at(hour: int, minute: int = 0, day_offset: int = 0) -> datetime:
        return datetime.combine(day + timedelta(days=day_offset), time(hour, minute))

    # 两个学生 A / B + 一个场地管理员（非学生）。
    user_a, token_a = _new_user(s, "A")
    user_b, token_b = _new_user(s, "B")
    user_admin, token_admin = _new_user(s, "ADM", role="VENUE_ADMIN")
    created_user_ids += [user_a.id, user_b.id, user_admin.id]

    venue = _new_venue(s, "VENUE")
    created_venue_ids.append(venue.id)

    # 为 A 创建 7 条预约，覆盖七种状态；B 创建 1 条（用于隔离验证）。
    a_statuses = [
        BOOKING_STATUS_PENDING_APPROVAL,
        BOOKING_STATUS_PENDING_CHECKIN,
        BOOKING_STATUS_CHECKED_IN,
        BOOKING_STATUS_COMPLETED,
        BOOKING_STATUS_CANCELLED,
        BOOKING_STATUS_NO_SHOW,
        BOOKING_STATUS_REJECTED,
    ]
    a_bookings: dict[str, Booking] = {}
    for idx, status in enumerate(a_statuses):
        b = Booking(
            booking_no="T" + uuid.uuid4().hex[:31],
            venue_id=venue.id,
            user_id=user_a.id,
            start_at=at(8 + idx * 2),
            end_at=at(9 + idx * 2),
            status=status,
        )
        s.add(b)
        s.flush()
        created_booking_ids.append(b.id)
        a_bookings[status] = b

    # 特殊规则快照：给 PENDING_APPROVAL 那条补一个 matched_rules 快照。
    a_bookings[BOOKING_STATUS_PENDING_APPROVAL].matched_rules = {
        "evaluated_at": _fmt(now),
        "requires_approval": True,
        "matched": [{"rule_type": "PARTICIPANTS_THRESHOLD", "reason": "参与人数 8 ≥ 阈值 5"}],
    }
    # 给 PENDING_APPROVAL 补审批信息（模拟已审批通过后仍遗留的审批字段）。
    a_bookings[BOOKING_STATUS_PENDING_APPROVAL].approved_by = user_admin.id
    a_bookings[BOOKING_STATUS_PENDING_APPROVAL].approved_at = at(8, 5)
    a_bookings[BOOKING_STATUS_PENDING_APPROVAL].approve_comment = "同意"
    # 给 CHECKED_IN 补签到时间。
    a_bookings[BOOKING_STATUS_CHECKED_IN].check_in_at = at(12, 5)

    # B 的一条预约（隔离验证用）。
    b_booking = Booking(
        booking_no="T" + uuid.uuid4().hex[:31],
        venue_id=venue.id,
        user_id=user_b.id,
        start_at=at(20),
        end_at=at(21),
        status=BOOKING_STATUS_PENDING_CHECKIN,
    )
    s.add(b_booking)
    s.flush()
    created_booking_ids.append(b_booking.id)

    s.commit()

    data = {
        "day": day,
        "at": at,
        "venue": venue,
        "user_a": user_a,
        "user_b": user_b,
        "token_a": token_a,
        "token_b": token_b,
        "token_admin": token_admin,
        "a_bookings": a_bookings,
        "b_booking": b_booking,
        "_venue_ids": created_venue_ids,
        "_user_ids": created_user_ids,
        "_booking_ids": created_booking_ids,
    }
    yield data

    # ---- 清理：预约 -> 场地（级联 hours）-> 用户（级联 roles）----
    cleanup = _db()
    try:
        cleanup.query(Booking).filter(Booking.id.in_(created_booking_ids)).delete(synchronize_session=False)
        for vid in created_venue_ids:
            obj = cleanup.get(Venue, vid)
            if obj is not None:
                cleanup.delete(obj)
        for uid in created_user_ids:
            obj = cleanup.get(User, uid)
            if obj is not None:
                cleanup.delete(obj)
        cleanup.commit()
    finally:
        cleanup.close()
        s.close()


def _list(token, params: dict | None = None):
    return client.get("/api/bookings", params=params or {}, headers=_auth(token))


def _detail(token, booking_id: int):
    return client.get(f"/api/bookings/{booking_id}", headers=_auth(token))


# --------------------------------------------------------------------------
# 列表
# --------------------------------------------------------------------------
def test_list_requires_auth(ctx):
    resp = _list(None)
    assert resp.status_code == 401, resp.text
    assert resp.json()["code"] == Code.UNAUTHORIZED


def test_list_non_student_forbidden(ctx):
    resp = _list(ctx["token_admin"])
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == Code.FORBIDDEN


def test_list_own_bookings(ctx):
    resp = _list(ctx["token_a"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["total"] == 7, data["total"]
    assert len(data["items"]) == 7
    assert data["page"] == 1
    assert data["page_size"] == 20
    # 核心字段齐全
    first = data["items"][0]
    for key in ["id", "booking_no", "venue_id", "venue_name", "start_at", "end_at", "status"]:
        assert key in first, key


def test_list_data_isolation_a_vs_b(ctx):
    # A 的列表不应包含 B 的预约。
    resp_a = _list(ctx["token_a"], {"page_size": 100})
    ids_a = {item["id"] for item in resp_a.json()["data"]["items"]}
    assert ctx["b_booking"].id not in ids_a

    # B 的列表只有自己的 1 条。
    resp_b = _list(ctx["token_b"])
    data_b = resp_b.json()["data"]
    assert data_b["total"] == 1
    assert data_b["items"][0]["id"] == ctx["b_booking"].id


def test_list_venue_name_joined(ctx):
    resp = _list(ctx["token_a"], {"page_size": 100})
    items = resp.json()["data"]["items"]
    for item in items:
        assert item["venue_name"] == ctx["venue"].name, item


def test_list_pagination(ctx):
    # page_size=3 时应分 3 页，总数仍为 7。
    page1 = _list(ctx["token_a"], {"page": 1, "page_size": 3}).json()["data"]
    page2 = _list(ctx["token_a"], {"page": 2, "page_size": 3}).json()["data"]
    page3 = _list(ctx["token_a"], {"page": 3, "page_size": 3}).json()["data"]
    assert page1["total"] == 7
    assert len(page1["items"]) == 3
    assert len(page2["items"]) == 3
    assert len(page3["items"]) == 1
    # 三页 id 无重复且并集为 7。
    all_ids = [i["id"] for i in page1["items"] + page2["items"] + page3["items"]]
    assert len(set(all_ids)) == 7


def test_list_page_size_out_of_range(ctx):
    resp = _list(ctx["token_a"], {"page_size": 101})
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == Code.VALIDATION_ERROR


def test_list_invalid_status_rejected(ctx):
    resp = _list(ctx["token_a"], {"status": "NOT_A_STATUS"})
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == Code.VALIDATION_ERROR


def test_list_status_filter_each(ctx):
    # 七种状态逐一筛选，每种状态恰好命中 1 条。
    for status in BOOKING_STATUSES:
        resp = _list(ctx["token_a"], {"status": status})
        data = resp.json()["data"]
        assert data["total"] == 1, f"{status}: {data}"
        assert data["items"][0]["status"] == status


def test_list_empty_structure(ctx):
    # B 按一个不存在的状态筛选 -> 空列表仍返回正确结构。
    resp = _list(ctx["token_b"], {"status": BOOKING_STATUS_CANCELLED})
    body = resp.json()
    assert body["code"] == 0
    assert body["data"] == {"items": [], "total": 0, "page": 1, "page_size": 20}


def test_list_stable_order(ctx):
    # 默认按 start_at DESC, id DESC 排序：A 最晚开始（REJECTED，14:00-15:00）排最前。
    resp = _list(ctx["token_a"], {"page_size": 100})
    items = resp.json()["data"]["items"]
    starts = [item["start_at"] for item in items]
    assert starts == sorted(starts, reverse=True), starts


# --------------------------------------------------------------------------
# 详情
# --------------------------------------------------------------------------
def test_detail_own_success(ctx):
    target = ctx["a_bookings"][BOOKING_STATUS_PENDING_CHECKIN]
    resp = _detail(ctx["token_a"], target.id)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["id"] == target.id
    assert data["user_id"] == ctx["user_a"].id
    assert data["status"] == BOOKING_STATUS_PENDING_CHECKIN
    assert data["venue_name"] == ctx["venue"].name


def test_detail_matched_rules_snapshot(ctx):
    target = ctx["a_bookings"][BOOKING_STATUS_PENDING_APPROVAL]
    resp = _detail(ctx["token_a"], target.id)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["matched_rules"]["requires_approval"] is True
    assert data["matched_rules"]["matched"][0]["rule_type"] == "PARTICIPANTS_THRESHOLD"
    # 审批信息真实存在才返回（approved_by 为审批人用户 ID，非空）。
    assert data["approved_by"] is not None
    assert data["approve_comment"] == "同意"


def test_detail_checkin_field(ctx):
    target = ctx["a_bookings"][BOOKING_STATUS_CHECKED_IN]
    resp = _detail(ctx["token_a"], target.id)
    data = resp.json()["data"]
    assert data["check_in_at"] is not None
    # 未结束字段为空。
    assert data["actual_end_at"] is None


def test_detail_cross_user_forbidden(ctx):
    # B 用 A 的 booking_id 不能读取 A 的详情（统一 404，不泄露存在性）。
    target = ctx["a_bookings"][BOOKING_STATUS_PENDING_CHECKIN]
    resp = _detail(ctx["token_b"], target.id)
    assert resp.status_code == 404, resp.text
    assert resp.json()["code"] == Code.NOT_FOUND


def test_detail_not_found(ctx):
    resp = _detail(ctx["token_a"], 999999999)
    assert resp.status_code == 404, resp.text
    assert resp.json()["code"] == Code.NOT_FOUND


def test_detail_requires_auth(ctx):
    target = ctx["a_bookings"][BOOKING_STATUS_PENDING_CHECKIN]
    resp = client.get(f"/api/bookings/{target.id}")
    assert resp.status_code == 401, resp.text
