"""S4-7-1 并发正确性测试（真实 Uvicorn + 真实 MySQL）。

场景覆盖（任务书 S4-7-1）：
  A. 50 个不同用户同一场地同一时段并发创建 -> 1 成功 49 冲突(30004)
  B. 同一用户 3 个不同场地并发创建 -> 2 成功 1 超配额(30010)
  C. 双重取消并发 -> 1 成功 1 状态非法(30011)，信用/审计不重复
  D. 双重提前结束并发 -> 1 成功 1 状态非法(30011)，+5 只一次
  E. 双重审批并发 -> 只有一次合法状态转换
  F. 取消与同槽新预约创建竞争
  G. 审批通过与同槽新预约创建竞争

每个场景：真实 httpx HTTP 请求，独立数据库连接（httpx.Client 每次请求独立），
Barrier 同步并发。所有测试数据用 S47T run_id 前缀，脚本末尾统一精确清理。

用法（需先启动 uvicorn）：
  python perf/test_concurrency.py
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import httpx

sys.path.insert(0, ".")

from perf.common import (  # noqa: E402
    BASE_URL,
    RUN_ID,
    TEST_PASSWORD,
    at,
    create_test_users,
    create_test_venue,
    fmt,
    http_login,
    run_concurrently,
)
from app.core.codes import BUSINESS_CODES  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.time_utils import now_shanghai  # noqa: E402
from app.models.booking import Booking  # noqa: E402
from app.models.credit import CreditAccount, CreditRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.user_role import UserRole  # noqa: E402
from app.models.venue import Venue, VenueHours  # noqa: E402

C = BUSINESS_CODES
CONCURRENCY = 50

_results: list[dict] = []


def _db():
    return get_session_factory()()


def _record(name: str, **kw):
    _results.append({"scenario": name, **kw})


def _post_booking(token: str, payload: dict):
    with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
        r = c.post("/api/bookings", json=payload, headers={"Authorization": f"Bearer {token}"})
        return r.status_code, r.json()


def _login_bulk(users):
    tokens = []
    for u in users:
        tokens.append(http_login(u["student_no"]))
    return tokens


# --------------------------------------------------------------------------
# 场景 A：50 用户同场地同槽
# --------------------------------------------------------------------------
def scenario_a_shared_slot():
    print("\n=== 场景 A：50 用户同场地同槽并发 ===")
    users = create_test_users(CONCURRENCY)
    venue_id = create_test_venue("SHARED")
    tokens = _login_bulk(users)

    day = (now_shanghai() + timedelta(days=2)).date()
    payload = {
        "venue_id": venue_id,
        "start_at": fmt(at(day, 10)),
        "end_at": fmt(at(day, 11)),
    }

    t0 = time.time()
    results = run_concurrently([lambda t=t: _post_booking(t, payload) for t in tokens])
    elapsed = time.time() - t0

    codes = [body.get("code") for _, body in results]
    success = codes.count(0)
    conflicts = codes.count(C["SLOT_CONFLICT"])
    http_200 = sum(1 for sc, _ in results if sc == 200)

    # 校验数据库只有 1 条该槽有效预约
    s = _db()
    try:
        rows = (
            s.query(Booking)
            .filter(
                Booking.venue_id == venue_id,
                Booking.start_at == at(day, 10),
                Booking.end_at == at(day, 11),
            )
            .count()
        )
    finally:
        s.close()

    _record("A_shared_slot", success=success, conflicts=conflicts, db_rows=rows,
            http_200=http_200, elapsed=round(elapsed, 3))
    print(f"  成功={success} 冲突={conflicts} DB该槽记录={rows} 耗时={elapsed:.3f}s")
    return venue_id, users, tokens, day


# --------------------------------------------------------------------------
# 场景 B：同用户三场地并发
# --------------------------------------------------------------------------
def scenario_b_quota():
    print("\n=== 场景 B：同用户三场地并发 ===")
    # 单个用户 + 3 场地
    u = create_test_users(1)[0]
    token = http_login(u["student_no"])
    venues = [create_test_venue(f"QUOTA{i}") for i in range(1, 4)]

    day = (now_shanghai() + timedelta(days=2)).date()
    slots = [(9, 10), (12, 13), (15, 16)]
    payloads = [
        {"venue_id": vid, "start_at": fmt(at(day, h1)), "end_at": fmt(at(day, h2))}
        for vid, (h1, h2) in zip(venues, slots)
    ]

    results = run_concurrently([lambda p=p: _post_booking(token, p) for p in payloads])
    codes = [body.get("code") for _, body in results]
    success = codes.count(0)
    limited = codes.count(C["ACTIVE_BOOKING_LIMIT"])

    s = _db()
    try:
        active = (
            s.query(Booking)
            .filter(
                Booking.venue_id.in_(venues),
                Booking.status.in_(("PENDING_APPROVAL", "PENDING_CHECKIN")),
            )
            .count()
        )
    finally:
        s.close()

    _record("B_quota", success=success, limited=limited, db_active=active)
    print(f"  成功={success} 超配额={limited} DB有效预约={active}")
    return u, venues, token, day


# --------------------------------------------------------------------------
# 场景 C：双重取消
# --------------------------------------------------------------------------
def scenario_c_double_cancel():
    print("\n=== 场景 C：双重取消并发 ===")
    u = create_test_users(1)[0]
    token = http_login(u["student_no"])
    venue_id = create_test_venue("CANCEL")

    day = (now_shanghai() + timedelta(days=2)).date()
    payload = {"venue_id": venue_id, "start_at": fmt(at(day, 10)), "end_at": fmt(at(day, 11))}
    _, body = _post_booking(token, payload)
    booking_id = body["data"]["id"]

    def cancel():
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.post(f"/api/bookings/{booking_id}/cancel", headers={"Authorization": f"Bearer {token}"})
            return r.status_code, r.json()

    results = run_concurrently([cancel, cancel])
    codes = [b.get("code") for _, b in results]
    success = codes.count(0)
    state_invalid = codes.count(C["STATE_INVALID"])

    s = _db()
    try:
        recs = s.query(CreditRecord).filter(CreditRecord.related_booking_id == booking_id).count()
    finally:
        s.close()

    _record("C_double_cancel", success=success, state_invalid=state_invalid, credit_records=recs)
    print(f"  成功={success} 状态非法={state_invalid} CreditRecord={recs}")
    return u, token, day, venue_id


# --------------------------------------------------------------------------
# 场景 D：双重提前结束
# --------------------------------------------------------------------------
def scenario_d_double_finish():
    print("\n=== 场景 D：双重提前结束并发 ===")
    u = create_test_users(1)[0]
    token = http_login(u["student_no"])
    venue_id = create_test_venue("FINISH")

    # 需要一条 CHECKED_IN 预约：直接构造（提前结束只允许 CHECKED_IN，且 now>start_at）
    s = _db()
    try:
        past = now_shanghai() - timedelta(hours=1)
        b = Booking(
            booking_no=f"T{datetime.now().strftime('%H%M%S%f')}",
            venue_id=venue_id,
            user_id=u["id"],
            start_at=past - timedelta(minutes=30),
            end_at=past + timedelta(minutes=30),
            status="CHECKED_IN",
        )
        s.add(b)
        s.flush()
        booking_id = b.id
        s.commit()
    finally:
        s.close()

    def finish():
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.post(f"/api/bookings/{booking_id}/finish", headers={"Authorization": f"Bearer {token}"})
            return r.status_code, r.json()

    results = run_concurrently([finish, finish])
    codes = [b.get("code") for _, b in results]
    success = codes.count(0)
    state_invalid = codes.count(C["STATE_INVALID"])

    s = _db()
    try:
        recs = (
            s.query(CreditRecord)
            .filter(CreditRecord.related_booking_id == booking_id, CreditRecord.type == "COMPLETE")
            .count()
        )
    finally:
        s.close()

    _record("D_double_finish", success=success, state_invalid=state_invalid, complete_records=recs)
    print(f"  成功={success} 状态非法={state_invalid} COMPLETE流水={recs}")
    return u, token, venue_id


# --------------------------------------------------------------------------
# 场景 E：双重审批
# --------------------------------------------------------------------------
def scenario_e_double_approve():
    print("\n=== 场景 E：双重审批并发 ===")
    # 需要一个管理员 + 一条 PENDING_APPROVAL 预约
    admin = create_test_users(1, role="VENUE_ADMIN")[0]
    # 场地管理员需授权场地
    s = _db()
    venue_id = create_test_venue("APPROVE")
    try:
        # 更新该管理员的 role，带 venue_id 授权
        role = s.query(UserRole).filter(UserRole.user_id == admin["id"]).first()
        role.venue_id = venue_id
        s.commit()
    finally:
        s.close()
    admin_token = http_login(admin["student_no"])

    # 学生创建一条会命中审批的预约：用有特殊规则的场地？
    # 简单方式：直接构造 PENDING_APPROVAL 预约
    stu = create_test_users(1)[0]
    s = _db()
    try:
        day = (now_shanghai() + timedelta(days=2)).date()
        b = Booking(
            booking_no=f"T{datetime.now().strftime('%H%M%S%f')}",
            venue_id=venue_id,
            user_id=stu["id"],
            start_at=at(day, 10),
            end_at=at(day, 11),
            status="PENDING_APPROVAL",
        )
        s.add(b)
        s.flush()
        booking_id = b.id
        s.commit()
    finally:
        s.close()

    def approve(decision):
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.post(
                f"/api/admin/bookings/{booking_id}/approve",
                json={"decision": decision, "comment": "S47并发"},
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            return r.status_code, r.json()

    # 一个 APPROVE 一个 REJECT 同时发出
    results = run_concurrently([lambda: approve("APPROVE"), lambda: approve("REJECT")])
    codes = [b.get("code") for _, b in results]
    success = codes.count(0)
    state_invalid = codes.count(C["STATE_INVALID"])

    s = _db()
    try:
        final = s.query(Booking).filter(Booking.id == booking_id).first()
        final_status = final.status if final else None
    finally:
        s.close()

    _record("E_double_approve", success=success, state_invalid=state_invalid, final_status=final_status)
    print(f"  成功={success} 状态非法={state_invalid} 最终状态={final_status}")
    return admin, stu, venue_id, day


# --------------------------------------------------------------------------
# 场景 F：取消与同槽新预约创建竞争
# --------------------------------------------------------------------------
def scenario_f_cancel_vs_create():
    print("\n=== 场景 F：取消与同槽新预约创建竞争 ===")
    # 用户 A 有一条预约，取消它；同时用户 B 抢同一槽
    ua = create_test_users(1)[0]
    ub = create_test_users(1)[0]
    token_a = http_login(ua["student_no"])
    token_b = http_login(ub["student_no"])
    venue_id = create_test_venue("CVSC")

    day = (now_shanghai() + timedelta(days=2)).date()
    payload = {"venue_id": venue_id, "start_at": fmt(at(day, 10)), "end_at": fmt(at(day, 11))}
    _, body = _post_booking(token_a, payload)
    booking_id = body["data"]["id"]

    def cancel_a():
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.post(f"/api/bookings/{booking_id}/cancel", headers={"Authorization": f"Bearer {token_a}"})
            return ("cancel", r.status_code, r.json())

    def create_b():
        return ("create", *_post_booking(token_b, payload))

    results = run_concurrently([cancel_a, create_b])
    cancel_ok = create_ok = False
    for kind, sc, body in results:
        if kind == "cancel" and body.get("code") == 0:
            cancel_ok = True
        if kind == "create" and body.get("code") == 0:
            create_ok = True

    # 最终该槽有效预约数
    s = _db()
    try:
        active = (
            s.query(Booking)
            .filter(
                Booking.venue_id == venue_id,
                Booking.start_at == at(day, 10),
                Booking.end_at == at(day, 11),
                Booking.status.in_(("PENDING_APPROVAL", "PENDING_CHECKIN", "CHECKED_IN")),
            )
            .count()
        )
    finally:
        s.close()

    _record("F_cancel_vs_create", cancel_ok=cancel_ok, create_ok=create_ok, db_active_slot=active)
    print(f"  取消成功={cancel_ok} 创建成功={create_ok} 该槽有效预约={active}")
    return ua, ub, token_a, token_b, venue_id, day


# --------------------------------------------------------------------------
# 场景 G：审批通过与同槽新预约创建竞争
# --------------------------------------------------------------------------
def scenario_g_approve_vs_create():
    print("\n=== 场景 G：审批通过与同槽新预约创建竞争 ===")
    admin = create_test_users(1, role="VENUE_ADMIN")[0]
    stu = create_test_users(1)[0]
    venue_id = create_test_venue("APVSC")
    s = _db()
    try:
        role = s.query(UserRole).filter(UserRole.user_id == admin["id"]).first()
        role.venue_id = venue_id
        s.commit()
    finally:
        s.close()
    admin_token = http_login(admin["student_no"])
    stu_token = http_login(stu["student_no"])

    day = (now_shanghai() + timedelta(days=2)).date()
    # 学生 A 创建一条 PENDING_APPROVAL（构造），管理员审批通过；同时学生 B 抢同槽
    stu2 = create_test_users(1)[0]
    stu2_token = http_login(stu2["student_no"])
    s = _db()
    try:
        b = Booking(
            booking_no=f"T{datetime.now().strftime('%H%M%S%f')}",
            venue_id=venue_id,
            user_id=stu["id"],
            start_at=at(day, 10),
            end_at=at(day, 11),
            status="PENDING_APPROVAL",
        )
        s.add(b)
        s.flush()
        booking_id = b.id
        s.commit()
    finally:
        s.close()

    def approve():
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.post(
                f"/api/admin/bookings/{booking_id}/approve",
                json={"decision": "APPROVE"},
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            return ("approve", r.status_code, r.json())

    def create():
        payload = {"venue_id": venue_id, "start_at": fmt(at(day, 10)), "end_at": fmt(at(day, 11))}
        return ("create", *_post_booking(stu2_token, payload))

    results = run_concurrently([approve, create])
    approve_ok = create_ok = False
    for kind, sc, body in results:
        if kind == "approve" and body.get("code") == 0:
            approve_ok = True
        if kind == "create" and body.get("code") == 0:
            create_ok = True

    s = _db()
    try:
        active = (
            s.query(Booking)
            .filter(
                Booking.venue_id == venue_id,
                Booking.start_at == at(day, 10),
                Booking.end_at == at(day, 11),
                Booking.status.in_(("PENDING_APPROVAL", "PENDING_CHECKIN", "CHECKED_IN")),
            )
            .count()
        )
    finally:
        s.close()

    _record("G_approve_vs_create", approve_ok=approve_ok, create_ok=create_ok, db_active_slot=active)
    print(f"  审批成功={approve_ok} 创建成功={create_ok} 该槽有效预约={active}")
    return admin, stu, stu2, venue_id, day


def main():
    print(f"RUN_ID={RUN_ID} BASE_URL={BASE_URL}")
    scenario_a_shared_slot()
    scenario_b_quota()
    scenario_c_double_cancel()
    scenario_d_double_finish()
    scenario_e_double_approve()
    scenario_f_cancel_vs_create()
    scenario_g_approve_vs_create()

    print("\n\n=== 汇总 ===")
    print(json.dumps(_results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
