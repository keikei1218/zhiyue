"""数字码签到（签到双通道：数字码备用入口）真实 MySQL 集成测试。

前置条件：``DB_READY=true``、已迁移至 0009、MySQL 可连接。

数据保护约定：
- 所有测试场地 / 用户 / 预约 / 数字码带 ``S51N<RUN>`` 前缀；
- 只清理本模块创建的记录（按 ID 精确删除），不使用 TRUNCATE / 全表删除；
- 不动既有预约、DEV 账号、历史数据。

覆盖（对应产品需求测试矩阵）：
- 正确数字码可签到；
- 错误数字码不能签到（30013）；
- 过期数字码不能签到（30013）；
- 数字码错误次数超限后不能签到；
- 数字码一次性消费：签到后不可重复使用（30013）；
- 已签到预约不能重复签到（30011）；
- 数字码签到后不能再用二维码重复签到（30011）；
- 二维码签到后不能再用数字码重复签到（30011）；
- 非预约用户不能替他人签到（404）；
- 不符合签到时间要求的预约不能签到（30014 / 30015）；
- 伪造服务端字段被 extra=forbid 拒绝（422）。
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
from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import (
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_PENDING_CHECKIN,
)
from app.models.credit import CreditAccount
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours
from app.models.venue_numeric_code import VenueNumericCode
from app.models.venue_qr_credential import (
    CREDENTIAL_ISSUANCE_SEED_TOOL,
    CREDENTIAL_MODE_PRODUCTION,
    VenueQrCredential,
)

client = TestClient(app)

RUN_ID = "S51N" + datetime.now().strftime("%m%d%H%M%S")
C = BUSINESS_CODES


def _db():
    return get_session_factory()()


def _new_venue(s, suffix: str) -> Venue:
    venue = Venue(name=f"{RUN_ID}_{suffix}", status="ENABLED", capacity=10, location="数字码测试场地")
    s.add(venue)
    s.flush()
    s.add(VenueHours(venue_id=venue.id, weekday=None, open_time=time(0), close_time=time(23, 59)))
    s.flush()
    return venue


def _new_user(s, suffix: str) -> tuple[User, str]:
    student_no = f"{RUN_ID}{suffix}"
    user = User(
        student_no=student_no,
        name=f"数字码测试用户{suffix}",
        password_hash=hash_password("S51test!pass"),
        is_active=True,
    )
    s.add(user)
    s.flush()
    s.add(UserRole(user_id=user.id, role="STUDENT"))
    s.add(CreditAccount(user_id=user.id, score=100, suspended_until=None))
    s.flush()
    token, _ = create_access_token(user.id)
    return user, token


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


@pytest.fixture(scope="module")
def ctx():
    s = _db()
    venue_ids: list[int] = []
    user_ids: list[int] = []
    booking_ids: list[int] = []
    numeric_ids: list[int] = []
    credential_ids: list[int] = []

    venue_a = _new_venue(s, "A")
    venue_b = _new_venue(s, "B")
    venue_ids += [venue_a.id, venue_b.id]

    student_a, token_a = _new_user(s, "A")
    student_b, token_b = _new_user(s, "B")
    user_ids += [student_a.id, student_b.id]

    s.commit()

    data = {
        "venue_a": venue_a,
        "venue_b": venue_b,
        "student_a": student_a,
        "student_b": student_b,
        "token_a": token_a,
        "token_b": token_b,
        "_venue_ids": venue_ids,
        "_user_ids": user_ids,
        "_booking_ids": booking_ids,
        "_numeric_ids": numeric_ids,
        "_credential_ids": credential_ids,
    }
    yield data

    cleanup = _db()
    try:
        cleanup.query(VenueNumericCode).filter(
            VenueNumericCode.id.in_(numeric_ids)
        ).delete(synchronize_session=False)
        cleanup.query(VenueQrCredential).filter(
            VenueQrCredential.id.in_(credential_ids)
        ).delete(synchronize_session=False)
        cleanup.query(BookingCheckin).filter(
            BookingCheckin.booking_id.in_(booking_ids)
        ).delete(synchronize_session=False)
        cleanup.query(AuditLog).filter(
            AuditLog.target_type == "booking", AuditLog.target_id.in_(booking_ids)
        ).delete(synchronize_session=False)
        cleanup.query(Booking).filter(Booking.id.in_(booking_ids)).delete(synchronize_session=False)
        cleanup.query(CreditAccount).filter(
            CreditAccount.user_id.in_(user_ids)
        ).delete(synchronize_session=False)
        for vid in venue_ids:
            obj = cleanup.get(Venue, vid)
            if obj is not None:
                cleanup.delete(obj)
        for uid in user_ids:
            obj = cleanup.get(User, uid)
            if obj is not None:
                cleanup.delete(obj)
        cleanup.commit()
    finally:
        cleanup.close()
        s.close()


# --------------------------------------------------------------------------
# 辅助
# --------------------------------------------------------------------------
def _make_booking(ctx, *, status, start_at=None, end_at=None, user=None, venue=None) -> int:
    s = _db()
    try:
        now = now_shanghai()
        u = user or ctx["student_a"]
        v = venue or ctx["venue_a"]
        b = Booking(
            booking_no="T" + uuid.uuid4().hex[:31],
            venue_id=v.id,
            user_id=u.id,
            start_at=start_at or now,
            end_at=end_at or (start_at or now) + timedelta(minutes=30),
            status=status,
        )
        s.add(b)
        s.commit()
        ctx["_booking_ids"].append(b.id)
        return b.id
    finally:
        s.close()


def _make_numeric(ctx, *, code=None, venue=None, active=True, expires_at=None,
                  max_attempts=None, failed_attempts=0, used_at=None) -> VenueNumericCode:
    s = _db()
    try:
        v = venue or ctx["venue_a"]
        c = VenueNumericCode(
            venue_id=v.id,
            code=code or ("9" + uuid.uuid4().hex[:5].zfill(5)),
            is_active=active,
            expires_at=expires_at,
            max_attempts=max_attempts,
            failed_attempts=failed_attempts,
            used_at=used_at,
        )
        s.add(c)
        s.commit()
        ctx["_numeric_ids"].append(c.id)
        return c
    finally:
        s.close()


def _make_qr_credential(ctx, *, venue=None, token=None) -> VenueQrCredential:
    s = _db()
    try:
        v = venue or ctx["venue_a"]
        c = VenueQrCredential(
            venue_id=v.id,
            token=token or ("QR" + uuid.uuid4().hex[:40]),
            mode=CREDENTIAL_MODE_PRODUCTION,
            issuance=CREDENTIAL_ISSUANCE_SEED_TOOL,
            is_active=True,
            expires_at=None,
        )
        s.add(c)
        s.commit()
        ctx["_credential_ids"].append(c.id)
        return c
    finally:
        s.close()


def _numeric_checkin(booking_id, venue_id, code, token=None):
    headers = _auth(token)
    resp = client.post(
        f"/api/bookings/{booking_id}/checkin/numeric",
        json={"venue_id": venue_id, "code": code},
        headers=headers,
    )
    return resp.status_code, resp.json()


def _qr_checkin(booking_id, venue_id, qr_token, token=None):
    headers = _auth(token)
    resp = client.post(
        f"/api/bookings/{booking_id}/checkin",
        json={"venue_id": venue_id, "qr_token": qr_token},
        headers=headers,
    )
    return resp.status_code, resp.json()


# --------------------------------------------------------------------------
# 1. 正确数字码签到
# --------------------------------------------------------------------------
def test_numeric_checkin_success(ctx):
    code_row = _make_numeric(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 200, body
    assert body["code"] == 0
    assert body["data"]["status"] == "CHECKED_IN"
    assert body["data"]["check_in_at"]

    # DB 校验：状态 + 签到记录 + 数字码已消费。
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == BOOKING_STATUS_CHECKED_IN
        assert b.check_in_at is not None
        ci = s.query(BookingCheckin).filter(BookingCheckin.booking_id == bid).first()
        assert ci is not None
        assert ci.qr_token == code_row.code  # 记录数字码（审计追溯）
        nc = s.get(VenueNumericCode, code_row.id)
        assert nc.used_at is not None  # 一次性消费
    finally:
        s.close()


# --------------------------------------------------------------------------
# 2. 错误数字码
# --------------------------------------------------------------------------
def test_numeric_checkin_wrong_code(ctx):
    _make_numeric(ctx, code="123456")
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, "999999", token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


# --------------------------------------------------------------------------
# 3. 过期数字码
# --------------------------------------------------------------------------
def test_numeric_checkin_expired(ctx):
    now = now_shanghai()
    code_row = _make_numeric(ctx, expires_at=now - timedelta(hours=1))
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


# --------------------------------------------------------------------------
# 4. 数字码错误次数限制
# --------------------------------------------------------------------------
def test_numeric_checkin_attempts_exceeded(ctx):
    code_row = _make_numeric(ctx, max_attempts=1, failed_attempts=1)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


def test_numeric_checkin_failure_increments_attempts(ctx):
    """数字码存在但场地不匹配时，累加该数字码的失败次数。"""
    # 数字码绑定 venue_b，但预约在 venue_a —— 用 venue_a 签到会走到
    # 数字码校验的 venue_mismatch 分支，触发失败次数累加。
    code_row = _make_numeric(ctx, code="654321", venue=ctx["venue_b"], max_attempts=3)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    # 用预约场地 venue_a 提交绑定了 venue_b 的数字码 → 数字码场地不符。
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]
    s = _db()
    try:
        nc = s.get(VenueNumericCode, code_row.id)
        assert nc.failed_attempts >= 1  # 场地不符被拒绝并累加
    finally:
        s.close()


# --------------------------------------------------------------------------
# 5. 数字码一次性消费（不可重复）
# --------------------------------------------------------------------------
def test_numeric_checkin_single_use(ctx):
    code_row = _make_numeric(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 200, body

    # 用同一数字码再签另一条预约应失败（已消费）。
    bid2 = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    st2, body2 = _numeric_checkin(bid2, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st2 == 400, body2
    assert body2["code"] == C["QR_VENUE_MISMATCH"]


# --------------------------------------------------------------------------
# 6. 已签到预约不能重复签到（数字码）
# --------------------------------------------------------------------------
def test_numeric_checkin_already_checked_in(ctx):
    code_row = _make_numeric(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_CHECKED_IN)
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["STATE_INVALID"]


# --------------------------------------------------------------------------
# 7/8. 双通道互斥
# --------------------------------------------------------------------------
def test_numeric_then_qr_cannot_double_checkin(ctx):
    """数字码签到后，二维码签到不能重复。"""
    code_row = _make_numeric(ctx)
    qr = _make_qr_credential(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)

    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 200, body

    st2, body2 = _qr_checkin(bid, ctx["venue_a"].id, qr.token, token=ctx["token_a"])
    assert st2 == 400, body2
    assert body2["code"] == C["STATE_INVALID"]


def test_qr_then_numeric_cannot_double_checkin(ctx):
    """二维码签到后，数字码签到不能重复。"""
    code_row = _make_numeric(ctx)
    qr = _make_qr_credential(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)

    st, body = _qr_checkin(bid, ctx["venue_a"].id, qr.token, token=ctx["token_a"])
    assert st == 200, body

    st2, body2 = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st2 == 400, body2
    assert body2["code"] == C["STATE_INVALID"]


# --------------------------------------------------------------------------
# 9. 越权（他人预约）
# --------------------------------------------------------------------------
def test_numeric_checkin_cross_user_forbidden(ctx):
    code_row = _make_numeric(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, user=ctx["student_a"])
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_b"])
    assert st == 404, body


# --------------------------------------------------------------------------
# 10. 时间窗口
# --------------------------------------------------------------------------
def test_numeric_checkin_too_early(ctx):
    code_row = _make_numeric(ctx)
    now = now_shanghai()
    start = (now + timedelta(minutes=30)).replace(second=0, microsecond=0)
    bid = _make_booking(
        ctx, status=BOOKING_STATUS_PENDING_CHECKIN,
        start_at=start, end_at=start + timedelta(minutes=30),
    )
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["CHECKIN_TOO_EARLY"]


def test_numeric_checkin_too_late(ctx):
    code_row = _make_numeric(ctx)
    now = now_shanghai()
    start = (now - timedelta(minutes=60)).replace(second=0, microsecond=0)
    bid = _make_booking(
        ctx, status=BOOKING_STATUS_PENDING_CHECKIN,
        start_at=start, end_at=start + timedelta(minutes=30),
    )
    st, body = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["CHECKIN_TOO_LATE"]


# --------------------------------------------------------------------------
# 11. 伪造服务端字段
# --------------------------------------------------------------------------
def test_numeric_checkin_reject_forged_fields(ctx):
    code_row = _make_numeric(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)
    resp = client.post(
        f"/api/bookings/{bid}/checkin/numeric",
        json={
            "venue_id": ctx["venue_a"].id,
            "code": code_row.code,
            "user_id": ctx["student_b"].id,
            "status": "CHECKED_IN",
        },
        headers=_auth(ctx["token_a"]),
    )
    assert resp.status_code == 422, resp.json()


# --------------------------------------------------------------------------
# 12. 并发重复数字码签到：仅一次有效转换
# --------------------------------------------------------------------------
def test_numeric_checkin_concurrent_single_transition(ctx):
    code_row = _make_numeric(ctx)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN)

    results: list[int] = []
    barrier = threading.Barrier(2)

    def do():
        barrier.wait()
        st, _ = _numeric_checkin(bid, ctx["venue_a"].id, code_row.code, token=ctx["token_a"])
        results.append(st)

    threads = [threading.Thread(target=do) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(200) == 1, results
    assert results.count(400) == 1, results

    s = _db()
    try:
        cnt = s.query(BookingCheckin).filter(BookingCheckin.booking_id == bid).count()
        assert cnt == 1
    finally:
        s.close()
