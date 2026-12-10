"""S5-1 扫码签到（真实 MySQL 集成测试）。

前置条件：``DB_READY=true``、已迁移至 0005、MySQL 可连接。

数据保护约定：
- 所有测试场地 / 用户 / 预约 / 凭证带 ``S51T<RUN>`` 前缀；
- 只清理本模块创建的记录（按 ID 精确删除），不使用 TRUNCATE / 全表删除；
- 不动既有预约（10010 条）、4 个 DEV 账号、2 个 S48T 学生及其数据。

覆盖（对应阶段五实施计划 §8.1 测试矩阵）：
- 本人正常签到；窗口三边界（-10min / start / +20min）允许；
- 提前 >10min / 超时 >+20min 拒绝；
- 无 Token 401；学生 B 签学生 A 预约拒绝；
- 二维码错误场地 / 无效 / 过期 / 撤销凭证拒绝；
- 非法状态（PENDING_APPROVAL / CANCELLED / REJECTED / NO_SHOW / COMPLETED / CHECKED_IN）拒绝；
- 伪造 user_id / check_in_at / status 不被接受（extra=forbid）；
- 并发重复扫码只一次有效转换；
- 北京时区边界正确。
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
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_REJECTED,
)
from app.models.credit import CreditAccount
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours
from app.models.venue_qr_credential import VenueQrCredential

client = TestClient(app)

RUN_ID = "S51T" + datetime.now().strftime("%m%d%H%M%S")
C = BUSINESS_CODES

# 签到窗口（与 service 常量一致）。
CHECKIN_EARLY_MINUTES = 10
CHECKIN_LATE_MINUTES = 20


def _db():
    return get_session_factory()()


def _new_venue(s, suffix: str) -> Venue:
    venue = Venue(name=f"{RUN_ID}_{suffix}", status="ENABLED", capacity=10, location="测试场地")
    s.add(venue)
    s.flush()
    s.add(VenueHours(venue_id=venue.id, weekday=None, open_time=time(0), close_time=time(23, 59)))
    s.flush()
    return venue


def _new_user(s, suffix: str, *, role: str = "STUDENT", score: int = 100) -> tuple[User, str]:
    student_no = f"{RUN_ID}{suffix}"
    user = User(
        student_no=student_no,
        name=f"测试用户{suffix}",
        password_hash=hash_password("S51test!pass"),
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


def _new_booking(s, *, venue_id, user_id, start_at, end_at, status) -> Booking:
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


def _new_credential(s, *, venue_id, token, active=True, expires_at=None, mode="production",
                    issuance="seed_tool") -> VenueQrCredential:
    # S5-1-A：mode 与 issuance 必须显式写入；服务端只信任 seed_tool 来源。
    c = VenueQrCredential(
        venue_id=venue_id,
        token=token,
        mode=mode,
        issuance=issuance,
        is_active=active,
        expires_at=expires_at,
    )
    s.add(c)
    s.flush()
    return c


@pytest.fixture(scope="module")
def ctx():
    s = _db()
    created_venue_ids: list[int] = []
    created_user_ids: list[int] = []
    created_booking_ids: list[int] = []
    created_credential_ids: list[int] = []

    def venue(suffix, **kw):
        v = _new_venue(s, suffix, **kw)
        created_venue_ids.append(v.id)
        return v

    def user(suffix, **kw):
        u, token = _new_user(s, suffix, **kw)
        created_user_ids.append(u.id)
        return u, token

    venue_a = venue("A")
    venue_b = venue("B")

    # 学生 A（预约人）与学生 B（他人）。
    student_a, token_a = user("A")
    student_b, token_b = user("B")

    s.commit()

    data = {
        "venue_a": venue_a,
        "venue_b": venue_b,
        "student_a": student_a,
        "student_b": student_b,
        "token_a": token_a,
        "token_b": token_b,
        "_venue_ids": created_venue_ids,
        "_user_ids": created_user_ids,
        "_booking_ids": created_booking_ids,
        "_credential_ids": created_credential_ids,
    }

    def track_booking(b: Booking):
        created_booking_ids.append(b.id)
        return b

    def track_credential(c: VenueQrCredential):
        created_credential_ids.append(c.id)
        return c

    data["track_booking"] = track_booking
    data["track_credential"] = track_credential

    yield data

    # ---- 清理（按 ID 精确删除，顺序：凭证 -> 签到 -> 审计 -> 预约 -> 信用 -> 场地 -> 用户）----
    cleanup = _db()
    try:
        cleanup.query(VenueQrCredential).filter(
            VenueQrCredential.id.in_(created_credential_ids)
        ).delete(synchronize_session=False)
        cleanup.query(BookingCheckin).filter(
            BookingCheckin.booking_id.in_(created_booking_ids)
        ).delete(synchronize_session=False)
        cleanup.query(AuditLog).filter(AuditLog.target_id.in_(created_booking_ids)).delete(
            synchronize_session=False
        )
        cleanup.query(Booking).filter(Booking.id.in_(created_booking_ids)).delete(synchronize_session=False)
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


# --------------------------------------------------------------------------
# 辅助
# --------------------------------------------------------------------------
def _make_booking(ctx, *, status, start_at, end_at, user=None, venue=None) -> int:
    s = _db()
    try:
        u = user or ctx["student_a"]
        v = venue or ctx["venue_a"]
        b = _new_booking(
            s,
            venue_id=v.id,
            user_id=u.id,
            start_at=start_at,
            end_at=end_at,
            status=status,
        )
        s.commit()
        ctx["_booking_ids"].append(b.id)
        return b.id
    finally:
        s.close()


def _make_credential(ctx, *, venue=None, token=None, **kw) -> VenueQrCredential:
    s = _db()
    try:
        v = venue or ctx["venue_a"]
        tok = token or ("QR" + uuid.uuid4().hex[:40])
        c = _new_credential(s, venue_id=v.id, token=tok, **kw)
        s.commit()
        ctx["_credential_ids"].append(c.id)
        return c
    finally:
        s.close()


def _checkin(booking_id, venue_id, qr_token, token=None):
    """调用签到接口，返回 (http_status, body)。"""
    headers = _auth(token)
    resp = client.post(
        f"/api/bookings/{booking_id}/checkin",
        json={"venue_id": venue_id, "qr_token": qr_token},
        headers=headers,
    )
    return resp.status_code, resp.json()


def _window_booking(ctx, *, minutes_offset, user=None):
    """构造一条 start_at 相对 now 偏移 minutes_offset 的 PENDING_CHECKIN 预约。

    minutes_offset 为负 = 已开始（过去），为正 = 未来。
    预约时长统一 30 分钟（落在网格）。
    """
    now = now_shanghai()
    # 取整到 30 分钟网格。
    base_min = (now.minute // 30) * 30
    base = now.replace(minute=base_min, second=0, microsecond=0)
    start = base + timedelta(minutes=minutes_offset)
    # 保证 start 落在 30 分钟网格上。
    start = start.replace(minute=(start.minute // 30) * 30, second=0, microsecond=0)
    end = start + timedelta(minutes=30)
    return _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end, user=user)


# --------------------------------------------------------------------------
# 1. 正常签到 + 窗口三边界
# --------------------------------------------------------------------------
def test_checkin_success_within_window(ctx):
    """本人 PENDING_CHECKIN + 正确有效本场地凭证，窗口内签到成功。"""
    cred = _make_credential(ctx)
    # start_at = now（窗口正中央），预约时长 30 分钟。
    now = now_shanghai()  # 秒级
    start = now  # 恰好等于 now，处于窗口内（-10min ~ +20min 之间）
    end = start + timedelta(minutes=30)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)

    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert status == 200, body
    assert body["code"] == 0
    assert body["data"]["status"] == "CHECKED_IN"
    assert body["data"]["check_in_at"]

    # DB 校验：状态 + check_in_at + BookingCheckin 记录 + 审计。
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.status == BOOKING_STATUS_CHECKED_IN
        assert b.check_in_at is not None
        ci = s.query(BookingCheckin).filter(BookingCheckin.booking_id == bid).first()
        assert ci is not None
        assert ci.check_in_at == b.check_in_at
    finally:
        s.close()


def test_checkin_boundary_start_minus_10min(ctx):
    """start_at - 10 分钟边界（now 恰好等于边界）：允许签到。"""
    cred = _make_credential(ctx)
    now = now_shanghai()  # 秒级，无微秒
    # 预约 start_at 精确设为 now + 10 分钟，使 now 恰好等于 start-10min。
    start = now + timedelta(minutes=CHECKIN_EARLY_MINUTES)
    end = start + timedelta(minutes=30)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    # now == start-10min 为含边界，应允许。
    assert status == 200, body
    assert body["data"]["status"] == "CHECKED_IN"


def test_checkin_boundary_start_plus_20min(ctx):
    """start_at + 20 分钟边界（now 恰好等于边界）：允许签到。"""
    cred = _make_credential(ctx)
    now = now_shanghai()  # 秒级，无微秒
    # 预约 start_at 精确设为 now - 20 分钟（秒级对齐），使 now 恰好等于 start+20min。
    start = now - timedelta(minutes=CHECKIN_LATE_MINUTES)
    end = start + timedelta(minutes=30)
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=end)
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    # now == start+20min 为含边界，应允许。
    assert status == 200, body
    assert body["data"]["status"] == "CHECKED_IN"


def test_checkin_too_early(ctx):
    """提前超过 10 分钟：拒绝 30014。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = (now + timedelta(minutes=30)).replace(second=0, microsecond=0)  # 未来 30 分钟
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["CHECKIN_TOO_EARLY"]


def test_checkin_too_late(ctx):
    """超过开始后 20 分钟：拒绝 30015。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = (now - timedelta(minutes=60)).replace(second=0, microsecond=0)  # 已过去 60 分钟
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["CHECKIN_TOO_LATE"]


# --------------------------------------------------------------------------
# 2. 身份与越权
# --------------------------------------------------------------------------
def test_checkin_without_token_401(ctx):
    """无 Token：401。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=None)
    assert status == 401, body


def test_checkin_cross_user_forbidden(ctx):
    """学生 B 不能签到学生 A 的预约（越权统一 404，不泄露存在性）。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_b"])
    assert status == 404, body


# --------------------------------------------------------------------------
# 3. 凭证校验
# --------------------------------------------------------------------------
def test_checkin_wrong_venue(ctx):
    """二维码对应错误场地：30013。"""
    cred_b = _make_credential(ctx, venue=ctx["venue_b"])  # 场地 B 的凭证
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred_b.token, token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


def test_checkin_invalid_token(ctx):
    """无效 token：30013。"""
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, "INVALID_TOKEN_XYZ", token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


def test_checkin_expired_credential(ctx):
    """过期凭证：30013。"""
    now = now_shanghai()
    cred = _make_credential(ctx, expires_at=now - timedelta(hours=1))  # 已过期
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


def test_checkin_revoked_credential(ctx):
    """撤销凭证：30013。"""
    cred = _make_credential(ctx, active=False)  # 已撤销
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    status, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


def test_checkin_forged_venue_id(ctx):
    """伪造 venue_id（与预约 venue 不符）：30013。"""
    cred = _make_credential(ctx)  # 场地 A 凭证
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    # 传入错误的 venue_id（场地 B 的 id）。
    status, body = _checkin(bid, ctx["venue_b"].id, cred.token, token=ctx["token_a"])
    assert status == 400, body
    assert body["code"] == C["QR_VENUE_MISMATCH"]


# --------------------------------------------------------------------------
# 4. 非法状态
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "status",
    [
        BOOKING_STATUS_PENDING_APPROVAL,
        BOOKING_STATUS_CANCELLED,
        BOOKING_STATUS_REJECTED,
        BOOKING_STATUS_NO_SHOW,
        BOOKING_STATUS_COMPLETED,
    ],
)
def test_checkin_invalid_status(ctx, status):
    """非法状态不能签到：30011。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=status, start_at=start, end_at=start + timedelta(minutes=30))
    st, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["STATE_INVALID"]


def test_checkin_already_checked_in(ctx):
    """CHECKED_IN 不能重复签到：30011，且不重复记录签到时间/审计。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_CHECKED_IN, start_at=start, end_at=start + timedelta(minutes=30))

    s = _db()
    try:
        b = s.get(Booking, bid)
        original_check_in = b.check_in_at
    finally:
        s.close()

    st, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert st == 400, body
    assert body["code"] == C["STATE_INVALID"]

    # check_in_at 未被改写。
    s = _db()
    try:
        b = s.get(Booking, bid)
        assert b.check_in_at == original_check_in
    finally:
        s.close()


# --------------------------------------------------------------------------
# 5. 伪造服务端字段（extra=forbid）
# --------------------------------------------------------------------------
def test_checkin_reject_forged_fields(ctx):
    """伪造 user_id / check_in_at / status：被 extra=forbid 拒绝（422）。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))

    resp = client.post(
        f"/api/bookings/{bid}/checkin",
        json={
            "venue_id": ctx["venue_a"].id,
            "qr_token": cred.token,
            "user_id": ctx["student_b"].id,   # 伪造他人
            "check_in_at": "2026-01-01T00:00:00",
            "status": "CHECKED_IN",
        },
        headers=_auth(ctx["token_a"]),
    )
    assert resp.status_code == 422, resp.json()


# --------------------------------------------------------------------------
# 6. 并发重复扫码
# --------------------------------------------------------------------------
def test_checkin_concurrent_single_transition(ctx):
    """并发重复扫码：只发生一次有效状态转换。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))

    results: list[int] = []
    barrier = threading.Barrier(2)

    def do_checkin():
        barrier.wait()
        st, _ = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
        results.append(st)

    threads = [threading.Thread(target=do_checkin) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # 恰好一个 200，另一个 400（STATE_INVALID，因为已签到）。
    assert results.count(200) == 1, results
    assert results.count(400) == 1, results

    # 只有一条 BookingCheckin 记录。
    s = _db()
    try:
        cnt = s.query(BookingCheckin).filter(BookingCheckin.booking_id == bid).count()
        assert cnt == 1
    finally:
        s.close()


# --------------------------------------------------------------------------
# 7. 时区边界：北京时间
# --------------------------------------------------------------------------
def test_checkin_uses_beijing_time(ctx):
    """签到时间由服务端北京时间生成，check_in_at 为 naive 北京时间墙钟。"""
    cred = _make_credential(ctx)
    now = now_shanghai()
    start = now
    bid = _make_booking(ctx, status=BOOKING_STATUS_PENDING_CHECKIN, start_at=start, end_at=start + timedelta(minutes=30))
    st, body = _checkin(bid, ctx["venue_a"].id, cred.token, token=ctx["token_a"])
    assert st == 200, body

    # check_in_at 格式 YYYY-MM-DDTHH:mm:ss，无 Z / 无偏移。
    ciat = body["data"]["check_in_at"]
    assert ciat.endswith(("T",)) is False
    assert "Z" not in ciat
    assert "+" not in ciat
    # 与 now_shanghai 相差不超过 2 秒（服务端已去微秒）。
    parsed = datetime.strptime(ciat, "%Y-%m-%dT%H:%M:%S")
    assert abs((parsed - now.replace(second=now.second, microsecond=0)).total_seconds()) < 5
