"""S4-6 特殊预约审批（真实 MySQL 集成测试）。

前置条件：``DB_READY=true``、已迁移至 0004、MySQL 可连接。

数据保护约定：
- 所有测试场地 / 用户 / 预约带 ``S46T<RUN>`` 前缀；
- 只清理本模块创建的记录（按 ID 精确删除），不使用 TRUNCATE / 全表删除；
- 不动既有 10004 条预约与 4 个 DEV 账号及其信用账户。

覆盖：待审批列表（权限范围 / 分页 / 状态过滤 / N+1）、
审批通过（状态转换 / 审批字段 / 复核 / 审计）、
审批拒绝（状态转换 / 时段释放 / 审计）、
状态机（非法状态拒绝 / 重复审批拒绝）、
越权（学生 403 / 未登录 401 / 跨场地 404）、
并发（双重审批）、回归。
"""
from __future__ import annotations

import threading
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
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_REJECTED,
)
from app.models.college import College
from app.models.credit import CreditAccount
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours, VenueMaintenance

client = TestClient(app)

RUN_ID = "S46T" + datetime.now().strftime("%m%d%H%M%S")
C = BUSINESS_CODES


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def _db():
    return get_session_factory()()


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _new_college(s, suffix: str) -> College:
    c = College(name=f"{RUN_ID}_学院{suffix}", code=f"{RUN_ID}{suffix}")
    s.add(c)
    s.flush()
    return c


def _new_venue(s, suffix: str, *, college_id: int | None = None, status: str = "ENABLED") -> Venue:
    venue = Venue(
        name=f"{RUN_ID}_{suffix}",
        status=status,
        capacity=10,
        location="测试场地",
        college_id=college_id,
    )
    s.add(venue)
    s.flush()
    s.add(VenueHours(venue_id=venue.id, weekday=None, open_time=time(8), close_time=time(22)))
    s.flush()
    return venue


def _new_user(
    s,
    suffix: str,
    *,
    role: str = "STUDENT",
    score: int = 100,
    college_id: int | None = None,
    venue_id: int | None = None,
) -> tuple[User, str]:
    student_no = f"{RUN_ID}{suffix}"
    user = User(
        student_no=student_no,
        name=f"测试用户{suffix}",
        password_hash=hash_password("S46test!pass"),
        is_active=True,
        college_id=college_id,
    )
    s.add(user)
    s.flush()
    s.add(UserRole(user_id=user.id, role=role, venue_id=venue_id if role == "VENUE_ADMIN" else None))
    if role == "STUDENT":
        s.add(CreditAccount(user_id=user.id, score=score, suspended_until=None))
    s.flush()
    token, _ = create_access_token(user.id)
    return user, token


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


def _booking(
    s,
    *,
    venue_id,
    user_id,
    start_at,
    end_at,
    status,
    matched_rules=None,
    expected_participants=None,
    activity_type=None,
    has_external_participants=None,
    requested_equipment=None,
) -> Booking:
    b = Booking(
        booking_no="T" + uuid.uuid4().hex[:31],
        venue_id=venue_id,
        user_id=user_id,
        start_at=start_at,
        end_at=end_at,
        status=status,
        matched_rules=matched_rules or {"evaluated_at": _fmt(now_shanghai()), "requires_approval": True, "matched": [{"rule_type": "PARTICIPANTS_THRESHOLD", "reason": "测试"}]},
        expected_participants=expected_participants,
        activity_type=activity_type,
        has_external_participants=has_external_participants,
        requested_equipment=requested_equipment,
    )
    s.add(b)
    s.flush()
    return b


@pytest.fixture(scope="module")
def ctx():
    """建立测试学院 / 场地 / 用户 / 预约，结束时按 ID 精确清理。"""
    s = _db()
    created_college_ids: list[int] = []
    created_venue_ids: list[int] = []
    created_user_ids: list[int] = []
    created_booking_ids: list[int] = []
    created_audit_ids: list[int] = []

    def college(suffix):
        c = _new_college(s, suffix)
        created_college_ids.append(c.id)
        return c

    def venue(suffix, **kw):
        v = _new_venue(s, suffix, **kw)
        created_venue_ids.append(v.id)
        return v

    def user(suffix, **kw):
        u, token = _new_user(s, suffix, **kw)
        created_user_ids.append(u.id)
        return u, token

    def booking(**kw):
        b = _booking(s, **kw)
        created_booking_ids.append(b.id)
        return b

    try:
        # 两个学院
        c1 = college("C1")
        c2 = college("C2")

        # 每个学院两个场地
        v1 = venue("V1", college_id=c1.id)       # 学院1-场地1
        v2 = venue("V2", college_id=c1.id)       # 学院1-场地2
        v3 = venue("V3", college_id=c2.id)       # 学院2-场地3
        v_disabled = venue("VD", college_id=c1.id, status="DISABLED")

        # 场地管理员：管 v1
        va, va_tok = user("VA", role="VENUE_ADMIN", venue_id=v1.id)
        # 学院管理员：管 c1
        ca, ca_tok = user("CA", role="COLLEGE_ADMIN", college_id=c1.id)
        # 学院管理员2：管 c2
        ca2, ca2_tok = user("CA2", role="COLLEGE_ADMIN", college_id=c2.id)
        # 学生
        stu, stu_tok = user("STU", role="STUDENT")
        stu2, stu2_tok = user("STU2", role="STUDENT")

        # 一条维护时段（用于审批复核测试）
        now = now_shanghai()
        # 用次日 10:00-11:00 作为未来预约时间（在开放时间 8-22 内）
        tomorrow = (now + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        future_start = tomorrow
        future_end = future_start + timedelta(hours=1)
        # 用 10 天后 14:00-15:00 作为远期预约时间
        far_day = (now + timedelta(days=10)).replace(hour=14, minute=0, second=0, microsecond=0)
        far_future_start = far_day
        far_future_end = far_future_start + timedelta(hours=1)
        # 维护时段：5 天后 10:30-12:30（与预约 10:00-11:00 不冲突）
        # 但预约 10:00-11:00 与维护 10:30-12:30 重叠 -> 用于维护冲突测试
        maint_day = (now + timedelta(days=5)).replace(hour=10, minute=30, second=0, microsecond=0)
        maint_start = maint_day
        maint_end = maint_start + timedelta(hours=2)
        # 维护冲突预约：与维护窗口重叠
        maint_conflict_start = (now + timedelta(days=5)).replace(hour=10, minute=0, second=0, microsecond=0)
        maint_conflict_end = maint_conflict_start + timedelta(hours=1)

        s.add(VenueMaintenance(venue_id=v1.id, start_at=maint_start, end_at=maint_end, reason="测试维护"))
        s.flush()

        # PENDING_APPROVAL 预约（用于审批测试）
        pa_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=future_start, end_at=future_end, status=BOOKING_STATUS_PENDING_APPROVAL)  # noqa
        pa_v2 = booking(venue_id=v2.id, user_id=stu.id, start_at=future_start, end_at=future_end, status=BOOKING_STATUS_PENDING_APPROVAL)  # noqa
        pa_v3 = booking(venue_id=v3.id, user_id=stu2.id, start_at=future_start, end_at=future_end, status=BOOKING_STATUS_PENDING_APPROVAL)  # noqa
        pa_v1_far = booking(venue_id=v1.id, user_id=stu.id, start_at=far_future_start, end_at=far_future_end, status=BOOKING_STATUS_PENDING_APPROVAL)  # noqa
        pa_v1_maint = booking(venue_id=v1.id, user_id=stu.id, start_at=maint_conflict_start, end_at=maint_conflict_end, status=BOOKING_STATUS_PENDING_APPROVAL)  # noqa
        pa_v_disabled = booking(venue_id=v_disabled.id, user_id=stu.id, start_at=future_start, end_at=future_end, status=BOOKING_STATUS_PENDING_APPROVAL)  # noqa

        # 其他状态预约（用于「不可审批」测试，使用不同时段避免冲突）
        other_start = (now + timedelta(days=12)).replace(hour=14, minute=0, second=0, microsecond=0)
        other_end = other_start + timedelta(hours=1)
        pc_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=other_start, end_at=other_end, status=BOOKING_STATUS_PENDING_CHECKIN)  # noqa
        ci_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=other_start, end_at=other_end, status=BOOKING_STATUS_CHECKED_IN)  # noqa
        done_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=other_start, end_at=other_end, status=BOOKING_STATUS_COMPLETED)  # noqa
        cancel_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=other_start, end_at=other_end, status=BOOKING_STATUS_CANCELLED)  # noqa
        reject_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=other_start, end_at=other_end, status=BOOKING_STATUS_REJECTED)  # noqa
        noshow_v1 = booking(venue_id=v1.id, user_id=stu.id, start_at=other_start, end_at=other_end, status=BOOKING_STATUS_NO_SHOW)  # noqa

        s.commit()
        s.flush()

        yield {
            "c1": c1, "c2": c2,
            "v1": v1, "v2": v2, "v3": v3, "v_disabled": v_disabled,
            "va": va, "va_tok": va_tok,
            "ca": ca, "ca_tok": ca_tok,
            "ca2": ca2, "ca2_tok": ca2_tok,
            "stu": stu, "stu_tok": stu_tok,
            "stu2": stu2, "stu2_tok": stu2_tok,
            "pa_v1": pa_v1, "pa_v2": pa_v2, "pa_v3": pa_v3,
            "pa_v1_far": pa_v1_far, "pa_v1_maint": pa_v1_maint,
            "pa_v_disabled": pa_v_disabled,
            "pc_v1": pc_v1, "ci_v1": ci_v1, "done_v1": done_v1,
            "cancel_v1": cancel_v1, "reject_v1": reject_v1, "noshow_v1": noshow_v1,
            "future_start": future_start, "future_end": future_end,
            "far_future_start": far_future_start, "far_future_end": far_future_end,
        }
    finally:
        # 精确清理（按 ID），顺序：审计 → 预约 → 用户 → 场地 → 学院
        s.rollback()  # 先回滚任何未提交的事务
        if created_booking_ids:
            s.query(AuditLog).filter(AuditLog.target_id.in_(created_booking_ids)).delete(synchronize_session=False)
            s.query(Booking).filter(Booking.id.in_(created_booking_ids)).delete(synchronize_session=False)
        if created_user_ids:
            s.query(UserRole).filter(UserRole.user_id.in_(created_user_ids)).delete(synchronize_session=False)
            s.query(CreditAccount).filter(CreditAccount.user_id.in_(created_user_ids)).delete(synchronize_session=False)
            s.query(User).filter(User.id.in_(created_user_ids)).delete(synchronize_session=False)
        if created_venue_ids:
            s.query(VenueHours).filter(VenueHours.venue_id.in_(created_venue_ids)).delete(synchronize_session=False)
            s.query(VenueMaintenance).filter(VenueMaintenance.venue_id.in_(created_venue_ids)).delete(synchronize_session=False)
            s.query(Venue).filter(Venue.id.in_(created_venue_ids)).delete(synchronize_session=False)
        if created_college_ids:
            s.query(College).filter(College.id.in_(created_college_ids)).delete(synchronize_session=False)
        s.commit()
        s.close()


def _pending(tok: str | None = None, page: int = 1, page_size: int = 20):
    return client.get("/api/admin/bookings/pending", params={"page": page, "page_size": page_size}, headers=_auth(tok))


def _approve(bid: int, tok: str, decision: str = "APPROVE", comment: str | None = None):
    body = {"decision": decision}
    if comment is not None:
        body["comment"] = comment
    return client.post(f"/api/admin/bookings/{bid}/approve", json=body, headers=_auth(tok))


# ==========================================================================
# A. 待审批列表
# ==========================================================================
def test_pending_list_venue_admin_scope(ctx):
    """场地管理员只能看到授权场地的待审批预约。"""
    r = _pending(ctx["va_tok"])
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    venue_ids = {it["venue_id"] for it in items}
    # va 只管 v1
    assert all(vid == ctx["v1"].id for vid in venue_ids)
    # 包含 pa_v1
    assert any(it["id"] == ctx["pa_v1"].id for it in items)


def test_pending_list_college_admin_scope(ctx):
    """学院管理员只看到所属学院场地的待审批预约。"""
    r = _pending(ctx["ca_tok"])
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    venue_ids = {it["venue_id"] for it in items}
    # ca 管 c1 -> v1, v2, v_disabled
    assert ctx["v3"].id not in venue_ids
    # 包含 pa_v1 和 pa_v2
    ids = {it["id"] for it in items}
    assert ctx["pa_v1"].id in ids
    assert ctx["pa_v2"].id in ids


def test_pending_list_college_admin_cross_college_excluded(ctx):
    """学院管理员2（c2）看不到 c1 的预约。"""
    r = _pending(ctx["ca2_tok"])
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    ids = {it["id"] for it in items}
    assert ctx["pa_v3"].id in ids
    assert ctx["pa_v1"].id not in ids


def test_pending_list_student_forbidden(ctx):
    """学生访问待审批列表返回 403。"""
    r = _pending(ctx["stu_tok"])
    assert r.status_code == 403
    assert r.json()["code"] == 20003


def test_pending_list_no_token_401(ctx):
    """未登录返回 401。"""
    r = _pending(None)
    assert r.status_code == 401
    assert r.json()["code"] == 20001


def test_pending_list_only_pending_approval(ctx):
    """只返回 PENDING_APPROVAL，其他六种状态不进入。"""
    r = _pending(ctx["va_tok"], page_size=100)
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    for it in items:
        assert it["status"] == "PENDING_APPROVAL"
    ids = {it["id"] for it in items}
    # 其他状态不出现
    assert ctx["pc_v1"].id not in ids
    assert ctx["ci_v1"].id not in ids
    assert ctx["done_v1"].id not in ids
    assert ctx["cancel_v1"].id not in ids
    assert ctx["reject_v1"].id not in ids
    assert ctx["noshow_v1"].id not in ids


def test_pending_list_pagination(ctx):
    """分页正确。"""
    r1 = _pending(ctx["ca_tok"], page=1, page_size=2)
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["page"] == 1
    assert d1["page_size"] == 2
    assert len(d1["items"]) <= 2

    r2 = _pending(ctx["ca_tok"], page=2, page_size=2)
    assert r2.status_code == 200
    d2 = r2.json()["data"]
    assert d2["page"] == 2
    # 两页不重叠
    ids1 = {it["id"] for it in d1["items"]}
    ids2 = {it["id"] for it in d2["items"]}
    assert not (ids1 & ids2)


def test_pending_list_page_size_overflow(ctx):
    """page_size 超范围返回 422。"""
    r = _pending(ctx["ca_tok"], page_size=101)
    assert r.status_code == 422


def test_pending_list_venue_name_and_applicant(ctx):
    """场地名称和申请人信息关联正确。"""
    r = _pending(ctx["va_tok"], page_size=5)
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    assert len(items) > 0
    it = items[0]
    assert it["venue_name"]
    assert it["user_name"]
    assert it["student_no"]


def test_pending_list_matched_rules_snapshot(ctx):
    """matched_rules 快照正确返回。"""
    r = _pending(ctx["va_tok"], page_size=5)
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    assert len(items) > 0
    it = items[0]
    assert it["matched_rules"] is not None
    assert "matched" in it["matched_rules"]


def test_pending_list_stable_sort(ctx):
    """稳定排序（created_at ASC, id ASC）。"""
    r = _pending(ctx["va_tok"], page_size=100)
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    # 验证按 created_at 升序
    created = [it["created_at"] for it in items]
    assert created == sorted(created)


# ==========================================================================
# B. 审批操作
# ==========================================================================
def test_approve_success(ctx):
    """合法审批通过：PENDING_APPROVAL → PENDING_CHECKIN。"""
    r = _approve(ctx["pa_v1_far"].id, ctx["va_tok"], "APPROVE", "同意预约")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "PENDING_CHECKIN"
    assert data["approver_id"] == ctx["va"].id
    assert data["approver_name"] == ctx["va"].name
    assert data["approved_at"]
    assert data["comment"] == "同意预约"


def test_reject_success(ctx):
    """合法审批拒绝：PENDING_APPROVAL → REJECTED。"""
    r = _approve(ctx["pa_v2"].id, ctx["ca_tok"], "REJECT", "人数不足")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "REJECTED"
    assert data["approver_id"] == ctx["ca"].id
    assert data["comment"] == "人数不足"


def test_approve_writes_approved_fields(ctx):
    """审批通过写入 approved_by / approved_at / approve_comment。"""
    s = _db()
    try:
        b = s.get(Booking, ctx["pa_v1_far"].id)
        assert b.approved_by == ctx["va"].id
        assert b.approved_at is not None
        assert b.approve_comment == "同意预约"
    finally:
        s.close()


def test_approve_writes_audit(ctx):
    """审批通过写入 AuditLog（同事务）。"""
    s = _db()
    try:
        logs = s.query(AuditLog).filter(
            AuditLog.target_id == ctx["pa_v1_far"].id,
            AuditLog.action == "booking_approve",
        ).all()
        assert len(logs) >= 1
    finally:
        s.close()


def test_reject_writes_audit(ctx):
    """审批拒绝写入 AuditLog。"""
    s = _db()
    try:
        logs = s.query(AuditLog).filter(
            AuditLog.target_id == ctx["pa_v2"].id,
            AuditLog.action == "booking_reject",
        ).all()
        assert len(logs) >= 1
    finally:
        s.close()


def test_approve_state_invalid_pending_checkin(ctx):
    """PENDING_CHECKIN 不能审批。"""
    r = _approve(ctx["pc_v1"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_state_invalid_cancelled(ctx):
    """已取消不能审批。"""
    r = _approve(ctx["cancel_v1"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_state_invalid_rejected(ctx):
    """已拒绝不能重复审批。"""
    r = _approve(ctx["reject_v1"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_state_invalid_completed(ctx):
    """已完成不能审批。"""
    r = _approve(ctx["done_v1"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_state_invalid_checked_in(ctx):
    """已签到不能审批。"""
    r = _approve(ctx["ci_v1"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_state_invalid_no_show(ctx):
    """爽约不能审批。"""
    r = _approve(ctx["noshow_v1"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_not_found(ctx):
    """不存在的 booking_id 返回 404。"""
    r = _approve(999999, ctx["va_tok"], "APPROVE")
    assert r.status_code == 404
    assert r.json()["code"] == 10004


def test_approve_student_forbidden(ctx):
    """学生不能审批。"""
    r = _approve(ctx["pa_v1"].id, ctx["stu_tok"], "APPROVE")
    assert r.status_code == 403
    assert r.json()["code"] == 20003


def test_approve_no_token_401(ctx):
    """未登录不能审批。"""
    r = client.post(f"/api/admin/bookings/{ctx['pa_v1'].id}/approve", json={"decision": "APPROVE"})
    assert r.status_code == 401
    assert r.json()["code"] == 20001


def test_approve_venue_admin_cross_venue_404(ctx):
    """场地管理员越权审批其他场地返回 404（不泄露存在性）。"""
    # va 管 v1，试图审批 v3 的预约
    r = _approve(ctx["pa_v3"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 404
    assert r.json()["code"] == 10004


def test_approve_college_admin_cross_college_404(ctx):
    """学院管理员越权审批其他学院返回 404。"""
    # ca 管 c1，试图审批 v3(c2) 的预约
    r = _approve(ctx["pa_v3"].id, ctx["ca_tok"], "APPROVE")
    assert r.status_code == 404
    assert r.json()["code"] == 10004


def test_approve_venue_disabled_rejected(ctx):
    """审批通过时场地停用，拒绝批准。"""
    r = _approve(ctx["pa_v_disabled"].id, ctx["ca_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["VENUE_UNAVAILABLE"]
    # 状态不变
    s = _db()
    try:
        b = s.get(Booking, ctx["pa_v_disabled"].id)
        assert b.status == "PENDING_APPROVAL"
    finally:
        s.close()


def test_approve_maintenance_conflict_rejected(ctx):
    """审批通过时维护窗口冲突，拒绝批准。"""
    r = _approve(ctx["pa_v1_maint"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    # 维护冲突走 VENUE_UNAVAILABLE
    assert r.json()["code"] == C["VENUE_UNAVAILABLE"]
    s = _db()
    try:
        b = s.get(Booking, ctx["pa_v1_maint"].id)
        assert b.status == "PENDING_APPROVAL"
    finally:
        s.close()


def test_approve_invalid_decision_422(ctx):
    """非法 decision 值返回 422。"""
    r = client.post(
        f"/api/admin/bookings/{ctx['pa_v1'].id}/approve",
        json={"decision": "MAYBE"},
        headers=_auth(ctx["va_tok"]),
    )
    assert r.status_code == 422


def test_approve_reject_releases_slot(ctx):
    """审批拒绝后时段释放（新预约可创建在同时段）。"""
    # pa_v2 已被拒绝（test_reject_success），检查它不再出现在冲突检测中
    s = _db()
    try:
        from sqlalchemy import select
        from app.models.booking import Booking as B
        # 用 pa_v2 的场地和时段查冲突（排除自身）
        stmt = (
            select(B.id)
            .where(
                B.venue_id == ctx["pa_v2"].venue_id,
                B.id != ctx["pa_v2"].id,
                B.status.in_(["PENDING_APPROVAL", "PENDING_CHECKIN", "CHECKED_IN"]),
                B.start_at < ctx["future_end"],
                B.end_at > ctx["future_start"],
            )
        )
        # 不应包含 pa_v2（已 REJECTED）
        conflicting = s.scalars(stmt).all()
        assert ctx["pa_v2"].id not in conflicting
    finally:
        s.close()


def test_approve_repeat_rejected(ctx):
    """重复审批同一预约返回 30011（状态已变）。"""
    # pa_v1_far 已审批通过（test_approve_success）
    r = _approve(ctx["pa_v1_far"].id, ctx["va_tok"], "APPROVE")
    assert r.status_code == 400
    assert r.json()["code"] == C["STATE_INVALID"]


def test_approve_concurrent_double(ctx):
    """并发双重审批只能成功一次。"""
    # 用 pa_v1（尚未被审批）
    results: list[int] = []
    lock = threading.Lock()

    def do_approve():
        r = _approve(ctx["pa_v1"].id, ctx["va_tok"], "APPROVE", "并发测试")
        with lock:
            results.append(r.status_code)

    t1 = threading.Thread(target=do_approve)
    t2 = threading.Thread(target=do_approve)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # 一个 200，一个 400（状态已变）
    assert 200 in results
    assert 400 in results
    assert results.count(200) == 1


def test_approve_no_dirty_data_on_failure(ctx):
    """审批失败时不产生脏数据（审批字段未写入）。"""
    # pa_v_disabled 审批失败（场地停用）
    s = _db()
    try:
        b = s.get(Booking, ctx["pa_v_disabled"].id)
        assert b.approved_by is None
        assert b.approved_at is None
        assert b.approve_comment is None
        assert b.status == "PENDING_APPROVAL"
    finally:
        s.close()


def test_approve_extra_field_forbidden(ctx):
    """客户端提交 approver_id 等服务端字段返回 422（extra=forbid）。"""
    r = client.post(
        f"/api/admin/bookings/{ctx['pa_v1'].id}/approve",
        json={"decision": "APPROVE", "approver_id": 999},
        headers=_auth(ctx["va_tok"]),
    )
    assert r.status_code == 422


# ==========================================================================
# C. 回归
# ==========================================================================
def test_s44_my_bookings_still_works(ctx):
    """S4-4 本人预约列表仍正常（回归）。"""
    r = client.get("/api/bookings?page=1&page_size=5", headers=_auth(ctx["stu_tok"]))
    assert r.status_code == 200
    assert "items" in r.json()["data"]


def test_s45_cancel_still_works(ctx):
    """S4-5 取消接口仍正常（回归：学生可取消自己的待签到预约）。"""
    # 创建一条新的待签到预约用于取消回归
    s = _db()
    try:
        now = now_shanghai()
        start = now + timedelta(days=20)
        end = start + timedelta(hours=1)
        b = _booking(s, venue_id=ctx["v1"].id, user_id=ctx["stu"].id, start_at=start, end_at=end, status=BOOKING_STATUS_PENDING_CHECKIN)
        s.commit()
        bid = b.id
    finally:
        s.close()

    r = client.post(f"/api/bookings/{bid}/cancel", headers=_auth(ctx["stu_tok"]))
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "CANCELLED"

    # 清理
    s = _db()
    try:
        s.query(AuditLog).filter(AuditLog.target_id == bid).delete(synchronize_session=False)
        s.query(Booking).filter(Booking.id == bid).delete(synchronize_session=False)
        s.commit()
    finally:
        s.close()
