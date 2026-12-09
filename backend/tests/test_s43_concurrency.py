"""S4-3 预约创建并发测试（真实 MySQL，多线程独立连接）。

两个场景：
- A：同一场地、相同时段、50 个不同用户并发创建 -> 只允许 1 条成功，其余 30004；
- B：同一用户、3 个不同场地、3 个不冲突时段并发创建 -> 最多 2 条成功，其余 30010。

每个请求由 FastAPI 依赖 ``get_db`` 分配独立 Session 与独立连接，
线程通过 ``threading.Barrier`` 同时发起，确保真正并发而非串行模拟。
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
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
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours

client = TestClient(app)

RUN_ID = "S43C" + datetime.now().strftime("%m%d%H%M%S")
C = BUSINESS_CODES
CONCURRENCY = 50


def _db():
    return get_session_factory()()


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _bulk_users(s, n: int) -> list[tuple[User, str]]:
    pwd = hash_password("S43conc!pass")
    out: list[tuple[User, str]] = []
    for i in range(n):
        u = User(student_no=f"{RUN_ID}U{i:03d}", name=f"并发测试{i:03d}", password_hash=pwd, is_active=True)
        s.add(u)
        s.flush()
        s.add(UserRole(user_id=u.id, role="STUDENT"))
        s.flush()
        token, _ = create_access_token(u.id)
        out.append((u, token))
    return out


def _venue(s, suffix: str, capacity: int | None = None) -> Venue:
    v = Venue(name=f"{RUN_ID}_{suffix}", capacity=capacity, status="ENABLED", location="并发测试场地")
    s.add(v)
    s.flush()
    s.add(VenueHours(venue_id=v.id, weekday=None, open_time=time(8), close_time=time(22)))
    s.flush()
    return v


def _run_concurrently(tasks):
    """tasks: list of callables；用 Barrier 让所有线程同一时刻发起。"""
    n = len(tasks)
    barrier = threading.Barrier(n)

    def wrap(fn):
        def _inner():
            barrier.wait(timeout=30)
            return fn()

        return _inner

    with ThreadPoolExecutor(max_workers=n) as pool:
        futures = [pool.submit(wrap(task)) for task in tasks]
        return [future.result() for future in futures]


@pytest.fixture(scope="module")
def ctx():
    s = _db()
    try:
        users = _bulk_users(s, CONCURRENCY)
        # 配额场景单独一个用户
        qu = User(student_no=f"{RUN_ID}QUOTA", name="配额并发用户", password_hash=hash_password("S43conc!pass"), is_active=True)
        s.add(qu)
        s.flush()
        s.add(UserRole(user_id=qu.id, role="STUDENT"))
        s.flush()
        quota_token, _ = create_access_token(qu.id)

        venue_a = _venue(s, "SHARED")
        venue_b = [_venue(s, f"QUOTA{i}") for i in range(1, 4)]
        s.commit()

        user_ids = [u.id for u, _ in users] + [qu.id]
        venue_ids = [venue_a.id] + [v.id for v in venue_b]

        now = now_shanghai()
        day = (now + timedelta(days=2)).date()

        def at(hour: int, minute: int = 0) -> datetime:
            return datetime.combine(day, time(hour, minute))

        yield {
            "tokens": [t for _, t in users],
            "quota_token": quota_token,
            "venue_a": venue_a.id,
            "venues_b": [v.id for v in venue_b],
            "at": at,
            "user_ids": user_ids,
            "venue_ids": venue_ids,
        }
    finally:
        # 清理：先删预约（按场地 + 用户），再删场地与用户
        cleanup = _db()
        try:
            uid_set = [u.id for u in cleanup.query(User).filter(User.student_no.like(f"{RUN_ID}%")).all()]
            vid_set = [v.id for v in cleanup.query(Venue).filter(Venue.name.like(f"{RUN_ID}%")).all()]
            if uid_set:
                cleanup.query(Booking).filter(Booking.user_id.in_(uid_set)).delete(synchronize_session=False)
            if vid_set:
                cleanup.query(Booking).filter(Booking.venue_id.in_(vid_set)).delete(synchronize_session=False)
            for vid in vid_set:
                obj = cleanup.get(Venue, vid)
                if obj is not None:
                    cleanup.delete(obj)
            for uid in uid_set:
                obj = cleanup.get(User, uid)
                if obj is not None:
                    cleanup.delete(obj)
            cleanup.commit()
        finally:
            cleanup.close()
            s.close()


def test_concurrent_same_slot_only_one_success(ctx):
    """测试 A：50 用户抢同一场地同一时段。"""
    payload = {
        "venue_id": ctx["venue_a"],
        "start_at": _fmt(ctx["at"](10)),
        "end_at": _fmt(ctx["at"](11)),
    }
    tokens = ctx["tokens"]

    def task(token):
        def _call():
            resp = client.post("/api/bookings", json=payload, headers={"Authorization": f"Bearer {token}"})
            return resp.status_code, resp.json()

        return _call

    results = _run_concurrently([task(t) for t in tokens])
    codes = [body["code"] for _, body in results]
    success = codes.count(0)
    conflicts = codes.count(C["SLOT_CONFLICT"])

    assert success == 1, f"应只有 1 条成功，实际 {success}；codes={codes}"
    assert conflicts == CONCURRENCY - 1, f"应有 {CONCURRENCY - 1} 条冲突，实际 {conflicts}；codes={codes}"

    s = _db()
    try:
        rows = (
            s.query(Booking)
            .filter(
                Booking.venue_id == ctx["venue_a"],
                Booking.start_at == ctx["at"](10),
                Booking.end_at == ctx["at"](11),
            )
            .count()
        )
        assert rows == 1, f"数据库中该时段应只有 1 条记录，实际 {rows}"
    finally:
        s.close()


def test_concurrent_quota_only_two_success(ctx):
    """测试 B：同一用户并发抢 3 个不同场地的独立时段。"""
    token = ctx["quota_token"]
    slots = [(9, 10), (12, 13), (15, 16)]
    payloads = [
        {"venue_id": vid, "start_at": _fmt(ctx["at"](h1)), "end_at": _fmt(ctx["at"](h2))}
        for vid, (h1, h2) in zip(ctx["venues_b"], slots)
    ]

    def task(payload):
        def _call():
            resp = client.post("/api/bookings", json=payload, headers={"Authorization": f"Bearer {token}"})
            return resp.status_code, resp.json()

        return _call

    results = _run_concurrently([task(p) for p in payloads])
    codes = [body["code"] for _, body in results]
    success = codes.count(0)
    limited = codes.count(C["ACTIVE_BOOKING_LIMIT"])

    assert success == 2, f"应只有 2 条成功，实际 {success}；codes={codes}"
    assert limited == 1, f"应有 1 条超配额，实际 {limited}；codes={codes}"

    s = _db()
    try:
        active = (
            s.query(Booking)
            .filter(
                Booking.venue_id.in_(ctx["venues_b"]),
                Booking.status.in_(("PENDING_APPROVAL", "PENDING_CHECKIN")),
            )
            .count()
        )
        assert active == 2, f"数据库中有效预约应为 2 条，实际 {active}"
    finally:
        s.close()
