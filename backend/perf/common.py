"""S4-7 真实 HTTP 并发/性能测试公共工具。

设计约束：
- 使用真实 Uvicorn（127.0.0.1:8000）+ 真实 MySQL，不做 TestClient 冒充；
- 测试数据统一用 ``S47T_<run_id>`` 前缀（用户 student_no / 场地 name），
  按 ID 精确清理，不触碰既有 DEV 数据、不删除 S42_PERF_* 场地；
- 用户密码统一弱口令（仅测试用户，非既有账号）。
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import httpx

from app.core.security import hash_password
from app.core.time_utils import now_shanghai
from app.models.booking import Booking
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours
from app.models.credit import CreditAccount
from app.core.database import get_session_factory

BASE_URL = "http://127.0.0.1:8000"
TEST_PASSWORD = "S47Test!pass"

# RUN_ID 通过环境变量在「测试进程」与「清理进程」之间保持一致；
# 未设置时按当前时间生成（用于单进程内的一次性冒烟）。
RUN_ID = os.environ.get("S47_RUN_ID") or ("S47T" + datetime.now().strftime("%m%d%H%M%S"))


def _db():
    return get_session_factory()()


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def at(day, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, datetime.min.time().replace(hour=hour, minute=minute))


# --------------------------------------------------------------------------
# 测试数据创建
# --------------------------------------------------------------------------
# 全局用户序号计数器（进程内唯一，避免不同场景复用 U000 导致 student_no 冲突）
_seq_counter = 0


def _next_suffix() -> str:
    global _seq_counter
    suffix = f"U{_seq_counter:03d}"
    _seq_counter += 1
    return suffix


def create_test_users(n: int, *, role: str = "STUDENT") -> list[dict]:
    """批量创建隔离测试用户，返回 [{id, student_no, token}]。

    密码用 hash_password 直接写库（与 S4-3 并发测试夹具一致），
    登录凭据即 student_no + TEST_PASSWORD，供真实 HTTP 登录用。
    student_no 用进程内单调递增序号，避免同 run_id 下重复。
    """
    s = _db()
    pwd = hash_password(TEST_PASSWORD)
    out: list[dict] = []
    try:
        for _ in range(n):
            suffix = _next_suffix()
            u = User(
                student_no=f"{RUN_ID}{suffix}",
                name=f"S47并发{suffix}",
                password_hash=pwd,
                is_active=True,
            )
            s.add(u)
            s.flush()
            s.add(UserRole(user_id=u.id, role=role))
            # 学生需要信用账户（取消/结束会用到）
            if role == "STUDENT":
                s.add(CreditAccount(user_id=u.id, score=100))
            s.flush()
            out.append({"id": u.id, "student_no": f"{RUN_ID}{suffix}"})
        s.commit()
        return out
    finally:
        s.close()


def create_test_venue(suffix: str, *, open_hour: int = 8, close_hour: int = 22) -> int:
    """创建隔离测试场地（开放 08:00-22:00），返回 venue_id。"""
    s = _db()
    try:
        v = Venue(
            name=f"{RUN_ID}_{suffix}",
            status="ENABLED",
            location="S47并发测试场地",
            capacity=None,
            college_id=1,
        )
        s.add(v)
        s.flush()
        s.add(VenueHours(venue_id=v.id, weekday=None, open_time=__time(open_hour), close_time=__time(close_hour)))
        s.commit()
        return v.id
    finally:
        s.close()


def __time(hour: int):
    from datetime import time as _time
    return _time(hour, 0)


# --------------------------------------------------------------------------
# 真实 HTTP 登录
# --------------------------------------------------------------------------
def http_login(student_no: str, password: str = TEST_PASSWORD) -> str:
    """通过真实 HTTP 登录获取 JWT token。"""
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as c:
        r = c.post("/api/auth/login", json={"username": student_no, "password": password})
        r.raise_for_status()
        return r.json()["data"]["token"]


# --------------------------------------------------------------------------
# 并发执行
# --------------------------------------------------------------------------
def run_concurrently(tasks, workers: int | None = None):
    """tasks: list of callables；用 Barrier 让所有任务同一时刻发起。"""
    n = len(tasks)
    workers = workers or n
    barrier = threading.Barrier(n)

    def wrap(fn):
        def _inner():
            barrier.wait(timeout=60)
            return fn()

        return _inner

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(wrap(t)) for t in tasks]
        return [f.result() for f in futures]


# --------------------------------------------------------------------------
# 清理
# --------------------------------------------------------------------------
def cleanup_test_data():
    """按 RUN_ID 前缀精确清理本轮创建的预约、场地、用户及关联记录。

    顺序：先删预约（外键指向场地/用户）-> 删信用流水/账户 -> 删场地 -> 删用户。
    只碰 RUN_ID 前缀的记录，不触碰既有数据。
    """
    s = _db()
    try:
        user_ids = [u.id for u in s.query(User).filter(User.student_no.like(f"{RUN_ID}%")).all()]
        venue_ids = [v.id for v in s.query(Venue).filter(Venue.name.like(f"{RUN_ID}%")).all()]

        if user_ids:
            s.query(Booking).filter(Booking.user_id.in_(user_ids)).delete(synchronize_session=False)
            from app.models.credit import CreditRecord
            s.query(CreditRecord).filter(CreditRecord.user_id.in_(user_ids)).delete(synchronize_session=False)
            from app.models.credit import CreditAccount as CA
            s.query(CA).filter(CA.user_id.in_(user_ids)).delete(synchronize_session=False)
        if venue_ids:
            s.query(Booking).filter(Booking.venue_id.in_(venue_ids)).delete(synchronize_session=False)

        for vid in venue_ids:
            v = s.get(Venue, vid)
            if v is not None:
                s.delete(v)
        for uid in user_ids:
            u = s.get(User, uid)
            if u is not None:
                s.delete(u)
        s.commit()
        return {"users": len(user_ids), "venues": len(venue_ids)}
    finally:
        s.close()
