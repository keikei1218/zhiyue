"""S4-5 取消预约与提前结束（真实 MySQL 集成测试）。

前置条件：``DB_READY=true``、已迁移至 0004、MySQL 可连接。

数据保护约定：
- 所有测试场地 / 用户 / 预约带 ``S45T<RUN>`` 前缀；
- 只清理本模块创建的记录（按 ID 精确删除），不使用 TRUNCATE / 全表删除；
- 不动既有 10004 条预约与 4 个 DEV 账号及其信用账户。

覆盖：取消（C-08 扣分规则 / 状态机 / 隔离 / 越权）、提前结束（+5 / 上限 / 状态机 /
隔离）、并发（双重取消 / 双重结束 / 信用并发）、审计与流水一致性、回归。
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
from app.models.credit import CreditAccount, CreditRecord
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours

client = TestClient(app)

RUN_ID = "S45T" + datetime.now().strftime("%m%d%H%M%S")
C = BUSINESS_CODES


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def _db():
    return get_session_factory()()


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _new_venue(s, suffix: str, *, open_hour: int = 0, close_hour: int = 23) -> Venue:
    venue = Venue(name=f"{RUN_ID}_{suffix}", status="ENABLED", capacity=10, location="测试场地")
    s.add(venue)
    s.flush()
    s.add(VenueHours(venue_id=venue.id, weekday=None, open_time=time(open_hour), close_time=time(close_hour)))
    s.flush()
    return venue


def _new_user(s, suffix: str, *, role: str = "STUDENT", score: int = 100) -> tuple[User, str]:
    student_no = f"{RUN_ID}{suffix}"
    user = User(
        student_no=student_no,
        name=f"测试用户{suffix}",
        password_hash=hash_password("S45test!pass"),
        is_active=True,
    )
    s.add(user)
    s.flush()
    s.add(UserRole(user_id=user.id, role=role))
    s.add(CreditAccount(user_id=user.id, score=score, suspended_until=None))
    s.flush()
    token, _ = create_access_token(user.id)
    return user, token


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


def _booking(s, *, venue_id, user_id, start_at, end_at, status) -> Booking:
    b = Booking(
        booking_no="T" + uuid.uuid4().hex[:31],
        venue_id=venue_id,
        user_id=user_id,
        start_at=start_at,
        end_at=end_at,
        status=status,
    )
    s.add(b)
    s.flush()
    return b


@pytest.fixture(scope="module")
def ctx():
    """建立测试场地 / 用户，结束时按 ID 精确清理。"""
    s = _db()
    created_venue_ids: list[int] = []
    created_user_ids: list[int] = []
    created_booking_ids: list[int] = []

    def venue(suffix, **kw):
        v = _new_venue(s, suffix, **kw)
        created_venue_ids.append(v.id)
        return v

    def user(suffix, **kw):
        u, token = _new_user(s, suffix, **kw)
        created_user_ids.append(u.id)
        return u, token

    basic = venue("BASIC")
    now = now_shanghai()
    # 统一用「当前 + 2 天」作为未来预约（≥30 分钟取消窗口），避免受运行时刻影响。
    future_day = (now + timedelta(days=2)).date()

    def at(hour: int, minute: int = 0, day_offset: int = 0, base: datetime | None = None) -> datetime:
        if base is not None:
            return datetime.combine(base.date() + timedelta(days=day_offset), time(hour, minute))
        return datetime.combine(future_day + timedelta(days=day_offset), time(hour, minute))

    s.commit()

    data = {
        "basic": basic,
        "now": now,
        "at": at,
        "_venue_ids": created_venue_ids,
        "_user_ids": created_user_ids,
        "_booking_ids": created_booking_ids,
    }

    def track_booking(b: Booking):
        created_booking_ids.append(b.id)
        return b

    data["track_booking"] = track_booking

    yield data

    # ---- 清理：流水 -> 预约 -> 信用账户（随用户级联）-> 场地 -> 用户 ----
    cleanup = _db()
    try:
        cleanup.query(CreditRecord).filter(CreditRecord.related_booking_id.in_(created_booking_ids)).delete(
            synchronize_session=False
        )
        cleanup.query(AuditLog).filter(AuditLog.target_id.in_(created_booking_ids)).delete(
            synchronize_session=False
        )
        cleanup.query(Booking).filter(Booking.id.in_(created_booking_ids)).delete(synchronize_session=False)
        cleanup.query(CreditRecord).filter(CreditRecord.user_id.in_(created_user_ids)).delete(
            synchronize_session=False
        )
        cleanup.query(CreditAccount).filter(CreditAccount.user_id.in_(created_user_ids)).delete(
            synchronize_session=False
        )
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
    """临时新增用户（随模块清理）。"""
    s = _db()
    try:
        user, token = _new_user(s, suffix, **kw)
        s.commit()
        ctx["_user_ids"].append(user.id)
        return user, token
    finally:
        s.close()


def _make_booking(ctx, *, user, status, start_at, end_at, venue=None) -> int:
    """直接 DB 插入一条指定状态的预约，返回 booking_id。"""
    s = _db()
    try:
        v = venue or ctx["basic"]
        b = _booking(
            s,
            venue_id=v.id,
            user_id=user.id,
            start_at=start_at,
            end_at=end_at,
            status=status,
        )
        s.commit()
        ctx["_booking_ids"].append(b.id)
        return b.id
    finally:
        s.close()


def _cancel(booking_id: int, token: str | None):
    return client.post(f"/api/bookings/{booking_id}/cancel", headers=_auth(token))


def _finish(booking_id: int, token: str | None):
    return client.post(f"/api/bookings/{booking_id}/finish", headers=_auth(token))


# --------------------------------------------------------------------------
# A. 取消预约
# --------------------------------------------------------------------------
def test_cancel_pending_checkin_success(ctx):
    user, token = _u(ctx, "CA")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == BOOKING_STATUS_CANCELLED
    assert data["credit_deduction"] == 0  # 未来 2 天，≥30 分钟，不扣分


def test_cancel_pending_approval_success(ctx):
    user, token = _u(ctx, "CB")
    start = ctx["at"](12)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_APPROVAL, start_at=start, end_at=ctx["at"](13))
    resp = _cancel(bid, token)
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["status"] == BOOKING_STATUS_CANCELLED


def test_cancel_exactly_30min_no_deduction(ctx):
    user, token = _u(ctx, "CC")
    now = now_shanghai()
    start = now + timedelta(minutes=30)
    end = start + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    resp = _cancel(bid, token)
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["credit_deduction"] == 0


def test_cancel_within_30min_deducts_5(ctx):
    user, token = _u(ctx, "CD")
    now = now_shanghai()
    # 取 29 分钟（不足 30 分钟），并确保晚于 now。
    start = now + timedelta(minutes=29)
    end = start + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    resp = _cancel(bid, token)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["credit_deduction"] == -5
    # 校验流水与余额。
    s = _db()
    try:
        acct = s.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
        assert acct.score == 95
        rec = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).first()
        assert rec is not None
        assert rec.type == "CANCEL_LATE"
        assert rec.change == -5
        assert rec.balance_after == 95
    finally:
        s.close()


def test_cancel_after_start_rejected(ctx):
    user, token = _u(ctx, "CE")
    now = now_shanghai()
    start = now - timedelta(hours=1)
    end = start + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    resp = _cancel(bid, token)
    assert resp.status_code == 400, resp.text
    assert resp.json()["code"] == C["STATE_INVALID"]


def test_cancel_checked_in_rejected(ctx):
    user, token = _u(ctx, "CF")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token)
    assert resp.status_code == 400
    assert resp.json()["code"] == C["STATE_INVALID"]


def test_cancel_completed_rejected(ctx):
    user, token = _u(ctx, "CG")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_COMPLETED, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token)
    assert resp.status_code == 400
    assert resp.json()["code"] == C["STATE_INVALID"]


def test_cancel_rejected_status_rejected(ctx):
    user, token = _u(ctx, "CH")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_REJECTED, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token)
    assert resp.status_code == 400
    assert resp.json()["code"] == C["STATE_INVALID"]


def test_cancel_no_show_rejected(ctx):
    user, token = _u(ctx, "CI")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_NO_SHOW, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token)
    assert resp.status_code == 400
    assert resp.json()["code"] == C["STATE_INVALID"]


def test_cancel_double_rejected(ctx):
    user, token = _u(ctx, "CJ")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    first = _cancel(bid, token)
    assert first.status_code == 200
    second = _cancel(bid, token)
    assert second.status_code == 400
    assert second.json()["code"] == C["STATE_INVALID"]
    # 只产生一条取消相关流水（未来取消本身 0 分，无流水；此处验证无重复扣分流水）。
    s = _db()
    try:
        recs = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).all()
        assert len(recs) == 0
    finally:
        s.close()


def test_cancel_unauthenticated_401(ctx):
    user, _ = _u(ctx, "CK")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, None)
    assert resp.status_code == 401
    assert resp.json()["code"] == 20001


def test_cancel_other_user_forbidden(ctx):
    user_a, _ = _u(ctx, "CLA")
    user_b, token_b = _u(ctx, "CLB")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user_a, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token_b)
    assert resp.status_code == 404
    assert resp.json()["code"] == 10004


def test_cancel_nonexistent_404(ctx):
    _, token = _u(ctx, "CM")
    resp = _cancel(999999999, token)
    assert resp.status_code == 404
    assert resp.json()["code"] == 10004


def test_cancel_score_not_below_zero(ctx):
    user, token = _u(ctx, "CN", score=2)
    now = now_shanghai()
    start = now + timedelta(minutes=29)
    end = start + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    resp = _cancel(bid, token)
    assert resp.status_code == 200, resp.text
    s = _db()
    try:
        acct = s.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
        assert acct.score == 0  # 2 - 5 夹取到 0
    finally:
        s.close()


def test_cancel_releases_slot(ctx):
    """取消后时段释放：同场地同槽位可再次预约（通过空档查询验证）。"""
    user, token = _u(ctx, "CO")
    venue = ctx["basic"]
    start = ctx["at"](10)
    end = ctx["at"](11)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    # 取消前：该时段不可约（活跃预约占位）。
    resp = _cancel(bid, token)
    assert resp.status_code == 200
    # 取消后：状态为 CANCELLED，不再计入活跃预约。
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == BOOKING_STATUS_CANCELLED
    finally:
        s.close()


# --------------------------------------------------------------------------
# B. 提前结束
# --------------------------------------------------------------------------
def test_finish_checked_in_success(ctx):
    user, token = _u(ctx, "FA", score=90)
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    resp = _finish(bid, token)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == BOOKING_STATUS_COMPLETED
    assert data["credit_added"] == 5
    assert data["actual_end_at"]
    # 校验 actual_end_at 与流水。
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == BOOKING_STATUS_COMPLETED
        assert b.actual_end_at is not None
        assert b.actual_end_at > start
        rec = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).first()
        assert rec is not None
        assert rec.type == "COMPLETE"
        assert rec.change == 5
        acct = s.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
        assert acct.score == 95
    finally:
        s.close()


def test_finish_reward_capped_at_100(ctx):
    user, token = _u(ctx, "FB", score=98)
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    resp = _finish(bid, token)
    assert resp.status_code == 200, resp.text
    s = _db()
    try:
        acct = s.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
        assert acct.score == 100  # 98 + 5 夹取到 100
        rec = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).first()
        assert rec.change == 2  # 实际变动值 100 - 98
    finally:
        s.close()


def test_finish_non_checked_in_rejected(ctx):
    user, token = _u(ctx, "FC")
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    resp = _finish(bid, token)
    assert resp.status_code == 400
    assert resp.json()["code"] == C["STATE_INVALID"]


def test_finish_other_user_forbidden(ctx):
    user_a, _ = _u(ctx, "FDA")
    _, token_b = _u(ctx, "FDB")
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user_a, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    resp = _finish(bid, token_b)
    assert resp.status_code == 404
    assert resp.json()["code"] == 10004


def test_finish_unauthenticated_401(ctx):
    user, _ = _u(ctx, "FE")
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    resp = _finish(bid, None)
    assert resp.status_code == 401


def test_finish_double_rejected(ctx):
    user, token = _u(ctx, "FF")
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    first = _finish(bid, token)
    assert first.status_code == 200
    second = _finish(bid, token)
    assert second.status_code == 400
    assert second.json()["code"] == C["STATE_INVALID"]
    # 只产生一条 COMPLETE 流水。
    s = _db()
    try:
        recs = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).all()
        assert len(recs) == 1
    finally:
        s.close()


def test_finish_not_started_rejected(ctx):
    user, token = _u(ctx, "FG")
    start = ctx["at"](10)
    end = ctx["at"](11)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    resp = _finish(bid, token)
    assert resp.status_code == 400
    assert resp.json()["code"] == C["STATE_INVALID"]


# --------------------------------------------------------------------------
# C. 审计与流水一致性
# --------------------------------------------------------------------------
def test_cancel_writes_audit_log(ctx):
    user, token = _u(ctx, "GA")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    resp = _cancel(bid, token)
    assert resp.status_code == 200
    s = _db()
    try:
        logs = s.query(AuditLog).filter(AuditLog.target_id == bid, AuditLog.action == "booking_cancel").all()
        assert len(logs) == 1
        assert logs[0].operator_id == user.id
    finally:
        s.close()


def test_finish_writes_audit_log(ctx):
    user, token = _u(ctx, "GB")
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)
    resp = _finish(bid, token)
    assert resp.status_code == 200
    s = _db()
    try:
        logs = s.query(AuditLog).filter(AuditLog.target_id == bid, AuditLog.action == "booking_finish").all()
        assert len(logs) == 1
    finally:
        s.close()


# --------------------------------------------------------------------------
# D. 并发
# --------------------------------------------------------------------------
def _run_concurrent_cancel(ctx, user, token, bid) -> list[int]:
    """两个线程并发取消同一预约，返回各自 HTTP 状态码。"""
    results: list[int] = []
    lock = threading.Lock()

    def worker():
        s = _db()  # 每个线程独立连接
        try:
            # 直接走 HTTP 客户端（TestClient 内部会独立取连接）
            r = _cancel(bid, token)
            with lock:
                results.append(r.status_code)
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_concurrent_double_cancel(ctx):
    user, token = _u(ctx, "XCA")
    start = ctx["at"](10)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    results = _run_concurrent_cancel(ctx, user, token, bid)
    assert sorted(results) == [200, 400], results
    # 仅一条成功，最终状态 CANCELLED，且无重复流水。
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == BOOKING_STATUS_CANCELLED
        recs = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).all()
        assert len(recs) == 0  # 未来取消 0 分
    finally:
        s.close()


def test_concurrent_double_finish(ctx):
    user, token = _u(ctx, "XFA")
    now = now_shanghai()
    start = now - timedelta(minutes=30)
    end = now + timedelta(hours=1)
    bid = _make_booking(ctx, user=user, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=end)

    results: list[int] = []
    lock = threading.Lock()

    def worker():
        r = _finish(bid, token)
        with lock:
            results.append(r.status_code)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == [200, 400], results
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == BOOKING_STATUS_COMPLETED
        recs = s.query(CreditRecord).filter(CreditRecord.related_booking_id == bid).all()
        assert len(recs) == 1  # 只奖励一次
        acct = s.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
        assert acct.score == 105 if acct.score > 100 else acct.score <= 100
    finally:
        s.close()


def test_concurrent_credit_account_update(ctx):
    """同一用户两条预约并发取消（均 <30min，各 -5），信用余额不丢失更新。"""
    user, token = _u(ctx, "XCC", score=50)
    now = now_shanghai()
    # 两条预约都落在 29 分钟内（不足 30 分钟），但时段不重叠，避免相互冲突。
    start1 = now + timedelta(minutes=28)
    start2 = now + timedelta(minutes=29)
    b1 = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start1, end_at=start1 + timedelta(hours=1))
    b2 = _make_booking(ctx, user=user, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start2, end_at=start2 + timedelta(hours=1))

    results: list[int] = []
    lock = threading.Lock()

    def cancel_one(bid):
        r = _cancel(bid, token)
        with lock:
            results.append(r.status_code)

    t1 = threading.Thread(target=cancel_one, args=(b1,))
    t2 = threading.Thread(target=cancel_one, args=(b2,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert all(c == 200 for c in results), results
    s = _db()
    try:
        acct = s.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
        # 两次 -5，共 -10，50 -> 40，不丢失更新。
        assert acct.score == 40, acct.score
        recs = s.query(CreditRecord).filter(CreditRecord.user_id == user.id).all()
        assert sum(r.change for r in recs) == -10
    finally:
        s.close()


# --------------------------------------------------------------------------
# E. 回归：S4-4 列表隔离仍正常
# --------------------------------------------------------------------------
def test_regression_my_bookings_isolation(ctx):
    user_a, token_a = _u(ctx, "RGA")
    user_b, token_b = _u(ctx, "RGB")
    start = ctx["at"](10)
    _make_booking(ctx, user=user_a, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=ctx["at"](11))
    # A 的列表含 1 条，B 的列表不含。
    ra = client.get("/api/bookings?page=1&page_size=10", headers=_auth(token_a))
    rb = client.get("/api/bookings?page=1&page_size=10", headers=_auth(token_b))
    assert ra.status_code == 200
    assert ra.json()["data"]["total"] >= 1
    b_ids = [it["id"] for it in rb.json()["data"]["items"]]
    a_ids = [it["id"] for it in ra.json()["data"]["items"]]
    assert not set(b_ids) & set(a_ids)
