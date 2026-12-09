"""S4-3 预约创建（真实 MySQL 集成测试）。

前置条件：``DB_READY=true``、已迁移至 0004、MySQL 可连接。

数据保护约定：
- 所有测试场地名称带 ``S43T<RUN>`` 前缀，测试用户学号带同一前缀；
- 只清理本模块创建的场地 / 用户 / 预约（按 ID 与前缀精确匹配），
  不使用 TRUNCATE / 全表删除，不影响既有 10004 条预约与 4 个 DEV 账号；
- 测试时间固定取「当前 + 2 天」的 08:00-22:00 区间内，
  保证落在 72 小时窗口内且不受运行时刻影响。

覆盖：C-01~C-12 基本校验、D-10 容量、D-2 特殊规则、Q5 编号、状态判定。
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.codes import BUSINESS_CODES
from app.core.database import get_session_factory
from app.core.jwt_token import create_access_token
from app.core.security import hash_password
from app.core.time_utils import now_shanghai
from app.main import app
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
)
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_special_rule import VenueSpecialRule

client = TestClient(app)

RUN_ID = "S43T" + datetime.now().strftime("%m%d%H%M%S")
BOOKING_NO_RE = re.compile(r"^B\d{8}\d{6,}$")

C = BUSINESS_CODES


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def _db():
    return get_session_factory()()


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _new_venue(
    s,
    suffix: str,
    *,
    capacity: int | None = 10,
    status: str = "ENABLED",
    rules: list[tuple[str, dict]] | None = None,
    open_hour: int = 8,
    close_hour: int = 22,
) -> Venue:
    venue = Venue(name=f"{RUN_ID}_{suffix}", status=status, capacity=capacity, location="自动化测试场地")
    s.add(venue)
    s.flush()
    s.add(VenueHours(venue_id=venue.id, weekday=None, open_time=time(open_hour), close_time=time(close_hour)))
    for rule_type, config in rules or []:
        s.add(
            VenueSpecialRule(venue_id=venue.id, rule_type=rule_type, is_enabled=True, config=config)
        )
    s.flush()
    return venue


def _new_user(s, suffix: str, *, role: str = "STUDENT") -> tuple[User, str]:
    student_no = f"{RUN_ID}{suffix}"
    user = User(
        student_no=student_no,
        name=f"测试用户{suffix}",
        password_hash=hash_password("S43test!pass"),
        is_active=True,
    )
    s.add(user)
    s.flush()
    s.add(UserRole(user_id=user.id, role=role))
    s.flush()
    token, _ = create_access_token(user.id)
    return user, token


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


def _create(payload: dict, token: str | None):
    return client.post("/api/bookings", json=payload, headers=_auth(token))


@pytest.fixture(scope="module")
def ctx():
    """建立测试场地 / 用户，结束时按 ID 精确清理。"""
    s = _db()
    created_venue_ids: list[int] = []
    created_user_ids: list[int] = []

    def venue(suffix, **kw):
        v = _new_venue(s, suffix, **kw)
        created_venue_ids.append(v.id)
        return v

    def user(suffix, **kw):
        u, token = _new_user(s, suffix, **kw)
        created_user_ids.append(u.id)
        return u, token

    now = now_shanghai()
    day = (now + timedelta(days=2)).date()

    def at(hour: int, minute: int = 0, day_offset: int = 0) -> datetime:
        base = datetime.combine(day + timedelta(days=day_offset), time(hour, minute))
        return base

    data = {
        "day": day,
        "at": at,
        "basic": venue("BASIC", capacity=10),
        "nocap": venue("NOCAP", capacity=None),
        "disabled": venue("DISABLED", capacity=10, status="DISABLED"),
        "threshold": venue("THRESHOLD", capacity=None, rules=[("PARTICIPANTS_THRESHOLD", {"min_participants": 5})]),
        "activity": venue("ACTIVITY", capacity=None, rules=[("ACTIVITY_TYPE", {"activity_types": ["ACADEMIC_LECTURE"]})]),
        "external": venue("EXTERNAL", capacity=None, rules=[("EXTERNAL_PARTICIPANTS", {})]),
        "equip": venue("EQUIP", capacity=None, rules=[("SPECIAL_EQUIPMENT", {"equipment_types": ["PROFESSIONAL_AUDIO"]})]),
        "broken": venue("BROKEN", capacity=None, rules=[("ACTIVITY_TYPE", {})]),
        "maint": venue("MAINT", capacity=10),
        "admin_token": user("ADMIN", role="VENUE_ADMIN")[1],
    }
    # 维护窗口：+2 天 14:00-15:00
    s.add(VenueMaintenance(venue_id=data["maint"].id, start_at=at(14), end_at=at(15), reason="测试维护"))
    s.commit()
    data["_venue_ids"] = created_venue_ids
    data["_user_ids"] = created_user_ids

    yield data

    # ---- 清理：预约 -> 场地（级联 hours/rules/maintenance）-> 用户（级联 roles）----
    cleanup = _db()
    try:
        cleanup.query(Booking).filter(Booking.venue_id.in_(created_venue_ids)).delete(synchronize_session=False)
        cleanup.query(Booking).filter(Booking.user_id.in_(created_user_ids)).delete(synchronize_session=False)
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


def _u(ctx, suffix: str, **kw):
    """在测试期临时新增用户（随模块清理）。"""
    s = _db()
    try:
        user, token = _new_user(s, suffix, **kw)
        s.commit()
        ctx["_user_ids"].append(user.id)
        return user, token
    finally:
        s.close()


def _v(ctx, suffix: str, **kw):
    """在测试期临时新增场地（随模块清理，避免用例之间时段互相干扰）。"""
    s = _db()
    try:
        venue = _new_venue(s, suffix, **kw)
        s.commit()
        ctx["_venue_ids"].append(venue.id)
        return venue
    finally:
        s.close()


# --------------------------------------------------------------------------
# C-01 / C-02 / C-05 / C-10 / C-11 时间规则
# --------------------------------------------------------------------------
def test_create_booking_success(ctx):
    _, token = _u(ctx, "OK1")
    venue = _v(ctx, "OK1V", capacity=10)
    resp = _create(
        {
            "venue_id": venue.id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "expected_participants": 5,
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["status"] == BOOKING_STATUS_PENDING_CHECKIN
    assert data["requires_approval"] is False
    assert data["venue_id"] == venue.id
    assert data["start_at"] == _fmt(ctx["at"](10))
    assert data["end_at"] == _fmt(ctx["at"](11))
    assert BOOKING_NO_RE.match(data["booking_no"]), data["booking_no"]
    # Q5：编号日期段来自 start_at，序号段来自自增主键
    assert data["booking_no"][1:9] == ctx["at"](10).strftime("%Y%m%d")
    assert int(data["booking_no"][9:]) == data["id"]
    assert data["matched_rules"] == []


def test_create_without_token_401(ctx):
    resp = client.post(
        "/api/bookings",
        json={"venue_id": ctx["basic"].id, "start_at": _fmt(ctx["at"](10)), "end_at": _fmt(ctx["at"](11))},
    )
    assert resp.status_code == 401, resp.text
    assert resp.json()["code"] == 20001


def test_non_student_forbidden(ctx):
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "expected_participants": 1,
        },
        ctx["admin_token"],
    )
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == 20003


def test_venue_not_found(ctx):
    _, token = _u(ctx, "NF1")
    resp = _create(
        {"venue_id": 999999999, "start_at": _fmt(ctx["at"](10)), "end_at": _fmt(ctx["at"](11))},
        token,
    )
    assert resp.status_code == 404, resp.text
    assert resp.json()["code"] == 10004


def test_disabled_venue_rejected(ctx):
    _, token = _u(ctx, "DIS1")
    resp = _create(
        {
            "venue_id": ctx["disabled"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["VENUE_UNAVAILABLE"]


def test_past_time_rejected(ctx):
    _, token = _u(ctx, "PAST")
    start = now_shanghai() - timedelta(hours=2)
    start = start.replace(minute=0, second=0, microsecond=0)
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(start),
            "end_at": _fmt(start + timedelta(hours=1)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["TIME_IN_PAST"]


def test_beyond_72h_rejected(ctx):
    _, token = _u(ctx, "FAR1")
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(ctx["at"](10, day_offset=5)),
            "end_at": _fmt(ctx["at"](11, day_offset=5)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["WINDOW_EXCEEDED"]


def test_duration_exceeded(ctx):
    _, token = _u(ctx, "LONG")
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](12, 30)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["DURATION_EXCEEDED"]


def test_grid_invalid(ctx):
    _, token = _u(ctx, "GRID")
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(ctx["at"](10, 7)),
            "end_at": _fmt(ctx["at"](11, 7)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["TIME_GRANULARITY_INVALID"]


def test_cross_day_rejected(ctx):
    _, token = _u(ctx, "CROSS")
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(ctx["at"](23)),
            "end_at": _fmt(ctx["at"](1, day_offset=1)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["CROSS_DAY_NOT_ALLOWED"]


def test_outside_open_hours(ctx):
    _, token = _u(ctx, "OPEN")
    resp = _create(
        {
            "venue_id": ctx["basic"].id,
            "start_at": _fmt(ctx["at"](6)),
            "end_at": _fmt(ctx["at"](7)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["TIME_INVALID"]


def test_maintenance_overlap(ctx):
    _, token = _u(ctx, "MAIN")
    resp = _create(
        {
            "venue_id": ctx["maint"].id,
            "start_at": _fmt(ctx["at"](14)),
            "end_at": _fmt(ctx["at"](15)),
            "expected_participants": 1,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["VENUE_UNAVAILABLE"]


# --------------------------------------------------------------------------
# C-03 / C-04 冲突与相邻
# --------------------------------------------------------------------------
def test_slot_conflict(ctx):
    _, token_a = _u(ctx, "CFA")
    _, token_b = _u(ctx, "CFB")
    first = _create(
        {
            "venue_id": ctx["nocap"].id,
            "start_at": _fmt(ctx["at"](9)),
            "end_at": _fmt(ctx["at"](10)),
        },
        token_a,
    )
    assert first.status_code == 200, first.text
    second = _create(
        {
            "venue_id": ctx["nocap"].id,
            "start_at": _fmt(ctx["at"](9, 30)),
            "end_at": _fmt(ctx["at"](10, 30)),
        },
        token_b,
    )
    assert second.status_code == 400
    assert second.json()["code"] == C["SLOT_CONFLICT"]


def test_adjacent_allowed(ctx):
    _, token_a = _u(ctx, "ADJA")
    _, token_b = _u(ctx, "ADJB")
    first = _create(
        {"venue_id": ctx["nocap"].id, "start_at": _fmt(ctx["at"](11)), "end_at": _fmt(ctx["at"](12))},
        token_a,
    )
    assert first.status_code == 200, first.text
    second = _create(
        {"venue_id": ctx["nocap"].id, "start_at": _fmt(ctx["at"](12)), "end_at": _fmt(ctx["at"](13))},
        token_b,
    )
    assert second.status_code == 200, second.text


def test_completed_booking_does_not_conflict(ctx):
    user, token = _u(ctx, "CMPL")
    s = _db()
    try:
        s.add(
            Booking(
                booking_no="T" + uuid.uuid4().hex[:31],
                venue_id=ctx["nocap"].id,
                user_id=user.id,
                start_at=ctx["at"](15),
                end_at=ctx["at"](16),
                status=BOOKING_STATUS_COMPLETED,
            )
        )
        s.commit()
    finally:
        s.close()
    resp = _create(
        {"venue_id": ctx["nocap"].id, "start_at": _fmt(ctx["at"](15)), "end_at": _fmt(ctx["at"](16))},
        token,
    )
    assert resp.status_code == 200, resp.text


def test_pending_approval_booking_conflicts(ctx):
    user, token = _u(ctx, "PAPR")
    s = _db()
    try:
        s.add(
            Booking(
                booking_no="T" + uuid.uuid4().hex[:31],
                venue_id=ctx["nocap"].id,
                user_id=user.id,
                start_at=ctx["at"](16),
                end_at=ctx["at"](17),
                status=BOOKING_STATUS_PENDING_APPROVAL,
            )
        )
        s.commit()
    finally:
        s.close()
    # 该用户已有 1 条待审批（计入配额），此请求仍应因时段冲突失败。
    resp = _create(
        {"venue_id": ctx["nocap"].id, "start_at": _fmt(ctx["at"](16)), "end_at": _fmt(ctx["at"](17))},
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["SLOT_CONFLICT"]


def test_cancelled_booking_does_not_conflict(ctx):
    user, token = _u(ctx, "CNCL")
    s = _db()
    try:
        s.add(
            Booking(
                booking_no="T" + uuid.uuid4().hex[:31],
                venue_id=ctx["nocap"].id,
                user_id=user.id,
                start_at=ctx["at"](17),
                end_at=ctx["at"](18),
                status=BOOKING_STATUS_CANCELLED,
            )
        )
        s.commit()
    finally:
        s.close()
    resp = _create(
        {"venue_id": ctx["nocap"].id, "start_at": _fmt(ctx["at"](17)), "end_at": _fmt(ctx["at"](18))},
        token,
    )
    assert resp.status_code == 200, resp.text


# --------------------------------------------------------------------------
# C-12 配额
# --------------------------------------------------------------------------
def test_active_booking_limit(ctx):
    """C-12：同一学生第 3 条有效未来预约被拒（用 3 个独立场地排除时段冲突干扰）。"""
    _, token = _u(ctx, "QUOT")
    venues = [_v(ctx, f"QUOT{i}", capacity=None) for i in range(1, 4)]
    hours = [9, 11, 13]
    results = [
        _create(
            {"venue_id": v.id, "start_at": _fmt(ctx["at"](h)), "end_at": _fmt(ctx["at"](h + 1))},
            token,
        )
        for v, h in zip(venues, hours)
    ]
    codes = [r.json()["code"] for r in results]
    assert codes.count(0) == 2, codes
    assert codes[-1] == C["ACTIVE_BOOKING_LIMIT"], codes


# --------------------------------------------------------------------------
# D-10 容量
# --------------------------------------------------------------------------
def test_capacity_null_without_participants(ctx):
    _, token = _u(ctx, "CNUL")
    resp = _create(
        {"venue_id": ctx["nocap"].id, "start_at": _fmt(ctx["at"](10)), "end_at": _fmt(ctx["at"](11))},
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["expected_participants"] is None


def test_capacity_requires_participants(ctx):
    _, token = _u(ctx, "CREQ")
    venue = _v(ctx, "CREQV", capacity=10)
    resp = _create(
        {"venue_id": venue.id, "start_at": _fmt(ctx["at"](10)), "end_at": _fmt(ctx["at"](11))},
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_participants_equal_capacity_ok(ctx):
    _, token = _u(ctx, "CEQU")
    venue = _v(ctx, "CEQUV", capacity=10)
    resp = _create(
        {
            "venue_id": venue.id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "expected_participants": 10,
        },
        token,
    )
    assert resp.status_code == 200, resp.text


def test_participants_exceed_capacity(ctx):
    _, token = _u(ctx, "CEXC")
    venue = _v(ctx, "CEXCV", capacity=10)
    resp = _create(
        {
            "venue_id": venue.id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "expected_participants": 11,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["CAPACITY_EXCEEDED"]


# --------------------------------------------------------------------------
# D-2 特殊规则
# --------------------------------------------------------------------------
def test_participants_threshold_missing(ctx):
    _, token = _u(ctx, "THM1")
    resp = _create(
        {"venue_id": ctx["threshold"].id, "start_at": _fmt(ctx["at"](10)), "end_at": _fmt(ctx["at"](11))},
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_participants_threshold_hit(ctx):
    _, token = _u(ctx, "THM2")
    resp = _create(
        {
            "venue_id": ctx["threshold"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "expected_participants": 6,
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == BOOKING_STATUS_PENDING_APPROVAL
    assert data["requires_approval"] is True
    assert data["matched_rules"][0]["rule_type"] == "PARTICIPANTS_THRESHOLD"


def test_participants_threshold_not_hit(ctx):
    _, token = _u(ctx, "THM3")
    resp = _create(
        {
            "venue_id": ctx["threshold"].id,
            "start_at": _fmt(ctx["at"](11)),
            "end_at": _fmt(ctx["at"](12)),
            "expected_participants": 3,
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_CHECKIN


def test_activity_type_hit(ctx):
    _, token = _u(ctx, "ACT1")
    resp = _create(
        {
            "venue_id": ctx["activity"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "activity_type": "ACADEMIC_LECTURE",
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_APPROVAL


def test_activity_type_not_hit(ctx):
    _, token = _u(ctx, "ACT2")
    resp = _create(
        {
            "venue_id": ctx["activity"].id,
            "start_at": _fmt(ctx["at"](11)),
            "end_at": _fmt(ctx["at"](12)),
            "activity_type": "COMPETITION",
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_CHECKIN


def test_activity_type_missing(ctx):
    _, token = _u(ctx, "ACT3")
    resp = _create(
        {"venue_id": ctx["activity"].id, "start_at": _fmt(ctx["at"](13)), "end_at": _fmt(ctx["at"](14))},
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_activity_type_invalid_enum(ctx):
    _, token = _u(ctx, "ACT4")
    resp = _create(
        {
            "venue_id": ctx["activity"].id,
            "start_at": _fmt(ctx["at"](13)),
            "end_at": _fmt(ctx["at"](14)),
            "activity_type": "NOT_A_TYPE",
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_external_true(ctx):
    _, token = _u(ctx, "EXT1")
    resp = _create(
        {
            "venue_id": ctx["external"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "has_external_participants": True,
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_APPROVAL


def test_external_false_is_valid_input(ctx):
    """false 是有效输入，不得当作「字段缺失」误判 30018。"""
    _, token = _u(ctx, "EXT2")
    resp = _create(
        {
            "venue_id": ctx["external"].id,
            "start_at": _fmt(ctx["at"](11)),
            "end_at": _fmt(ctx["at"](12)),
            "has_external_participants": False,
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_CHECKIN
    assert resp.json()["data"]["has_external_participants"] is False


def test_external_missing(ctx):
    _, token = _u(ctx, "EXT3")
    resp = _create(
        {"venue_id": ctx["external"].id, "start_at": _fmt(ctx["at"](13)), "end_at": _fmt(ctx["at"](14))},
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_external_explicit_null(ctx):
    _, token = _u(ctx, "EXT4")
    resp = _create(
        {
            "venue_id": ctx["external"].id,
            "start_at": _fmt(ctx["at"](13)),
            "end_at": _fmt(ctx["at"](14)),
            "has_external_participants": None,
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_equipment_hit(ctx):
    _, token = _u(ctx, "EQP1")
    resp = _create(
        {
            "venue_id": ctx["equip"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "requested_equipment": ["PROFESSIONAL_AUDIO"],
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_APPROVAL


def test_equipment_empty_list(ctx):
    """空数组是有效输入，且不命中审批。"""
    _, token = _u(ctx, "EQP2")
    resp = _create(
        {
            "venue_id": ctx["equip"].id,
            "start_at": _fmt(ctx["at"](11)),
            "end_at": _fmt(ctx["at"](12)),
            "requested_equipment": [],
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_PENDING_CHECKIN
    assert resp.json()["data"]["requested_equipment"] == []


def test_equipment_missing(ctx):
    _, token = _u(ctx, "EQP3")
    resp = _create(
        {"venue_id": ctx["equip"].id, "start_at": _fmt(ctx["at"](13)), "end_at": _fmt(ctx["at"](14))},
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_equipment_invalid_enum(ctx):
    _, token = _u(ctx, "EQP4")
    resp = _create(
        {
            "venue_id": ctx["equip"].id,
            "start_at": _fmt(ctx["at"](13)),
            "end_at": _fmt(ctx["at"](14)),
            "requested_equipment": ["NOT_EQUIPMENT"],
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


def test_broken_rule_config_fail_closed(ctx):
    _, token = _u(ctx, "BRK1")
    resp = _create(
        {
            "venue_id": ctx["broken"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "activity_type": "ACADEMIC_LECTURE",
        },
        token,
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == C["RULE_INPUT_INVALID"]


# --------------------------------------------------------------------------
# matched_rules 快照与状态
# --------------------------------------------------------------------------
def test_matched_rules_snapshot_persisted(ctx):
    user, token = _u(ctx, "SNP1")
    resp = _create(
        {
            "venue_id": ctx["threshold"].id,
            "start_at": _fmt(ctx["at"](12)),
            "end_at": _fmt(ctx["at"](13)),
            "expected_participants": 8,
        },
        token,
    )
    assert resp.status_code == 200, resp.text
    booking_id = resp.json()["data"]["id"]

    s = _db()
    try:
        row = s.get(Booking, booking_id)
        assert row is not None
        assert row.status == BOOKING_STATUS_PENDING_APPROVAL
        snapshot = row.matched_rules
        assert snapshot["requires_approval"] is True
        assert snapshot["matched"][0]["rule_type"] == "PARTICIPANTS_THRESHOLD"
        assert snapshot["evaluated_at"]
        assert row.expected_participants == 8
    finally:
        s.close()


def test_request_rejects_client_matched_rules(ctx):
    """客户端不得提交服务端快照 / user_id（extra=forbid）。"""
    _, token = _u(ctx, "FORB1")
    resp = _create(
        {
            "venue_id": ctx["nocap"].id,
            "start_at": _fmt(ctx["at"](10)),
            "end_at": _fmt(ctx["at"](11)),
            "matched_rules": {"matched": []},
        },
        token,
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == 10002
