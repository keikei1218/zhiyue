"""S4-8 全流程联调测试（真实 Uvicorn + 真实 MySQL）。

端到端验证阶段四核心流程（任务书第 6-11 节）：
1. 学生登录与空档查询
2. 正常预约创建（→ PENDING_CHECKIN）
3. 特殊预约创建（→ PENDING_APPROVAL）
4. 我的预约列表与详情
5. 取消预约
6. 提前结束（CHECKED_IN fixture）
7. 特殊预约审批（通过 + 拒绝）
8. 学生端审批结果回显
9. 数据隔离与越权

全部真实 httpx HTTP 请求。测试数据 S48T run_id，人工验证前不清理。

用法（需先启动 uvicorn + 运行 prepare_s48_data.py）：
  S48_RUN_ID=xxx python perf/test_s48_integration.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta

import httpx

sys.path.insert(0, ".")

from app.core.time_utils import now_shanghai  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.models.booking import Booking  # noqa: E402

BASE_URL = "http://127.0.0.1:8000"
RUN_ID = os.environ.get("S48_RUN_ID") or ("S48T" + datetime.now().strftime("%m%d%H%M%S"))
TEST_PASSWORD = "S48Test!pass"

# DEV 账号明文密码（.seed_credentials.txt 中的 hex）
DEV_STUDENT_B = ("DEV2024002", "17aeef3cd6456c57a1319dee6b7cc6cb")
DEV_COLLEGE_ADMIN = ("DEVADMINA", "11f53e374cdfabd38f6fc8d5632384c9")

VENUE_SPECIAL = 56  # 有 SPECIAL_EQUIPMENT(PROFESSIONAL_AUDIO) 规则

_results: list[dict] = []


def _record(name, **kw):
    _results.append({"flow": name, **kw})


def _login(username, password):
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as c:
        r = c.post("/api/auth/login", json={"username": username, "password": password})
        return r.status_code, r.json()


def _get(path, token=None, params=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as c:
        r = c.get(path, params=params, headers=headers)
        return r.status_code, r.json()


def _post(path, token=None, json_body=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as c:
        r = c.post(path, json=json_body, headers=headers)
        return r.status_code, r.json()


def _db():
    return get_session_factory()()


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def _find_slot(avail_items, venue_id, hour_hint=None, duration_min=60):
    """从空档查询结果中为指定场地找一个空闲时段，返回 (start_at, end_at) 字符串。

    空档返回的是合并后的连续区间，需截取 duration_min 分钟的合法预约时段
    （预约最长 120 分钟，这里默认取 60 分钟）。
    优先找包含 hour_hint 的时段；否则取第一个空闲时段。
    """
    def _cut(start_str, end_str):
        # 从 start 起截取 duration_min 分钟（落在 30 分钟网格上）
        from datetime import datetime as _dt
        s = _dt.fromisoformat(start_str)
        e = s + timedelta(minutes=duration_min)
        return start_str, e.strftime("%Y-%m-%dT%H:%M:%S")

    for it in avail_items:
        if it["venue_id"] != venue_id:
            continue
        for slot in it["slots"]:
            s = slot["start_at"]
            if hour_hint is not None and s[11:13] == f"{hour_hint:02d}":
                return _cut(s, slot["end_at"])
    for it in avail_items:
        if it["venue_id"] == venue_id and it["slots"]:
            return _cut(it["slots"][0]["start_at"], it["slots"][0]["end_at"])
    return None, None


def main():
    print(f"RUN_ID={RUN_ID}")
    day = (now_shanghai() + timedelta(days=2)).date()
    day_str = day.isoformat()

    # ---- 流程 1：登录 + 空档查询 ----
    sc, login_body = _login(*DEV_STUDENT_B)
    stu_token = login_body.get("data", {}).get("token")
    _record("1_login_student", http=sc, code=login_body.get("code"), has_token=bool(stu_token))
    print(f"[1] 学生登录: http={sc} code={login_body.get('code')} token={'有' if stu_token else '无'}")

    sc, avail_body = _get("/api/venues/available", params={"date": day_str, "page": 1, "page_size": 100})
    total = avail_body.get("data", {}).get("total")
    avail_items = avail_body.get("data", {}).get("items", [])
    _record("1_available_query", http=sc, code=avail_body.get("code"), total=total)
    print(f"[1] 空档查询 day+2: http={sc} code={avail_body.get('code')} total={total}")

    # ---- 流程 2：普通预约创建（venue 54 无规则，动态选时段）----
    normal_venue = 54
    ns, ne = _find_slot(avail_items, normal_venue, hour_hint=10)
    payload_normal = {"venue_id": normal_venue, "start_at": ns, "end_at": ne, "expected_participants": 10}
    sc, create_body = _post("/api/bookings", stu_token, payload_normal)
    normal_status = create_body.get("data", {}).get("status") if create_body.get("data") else None
    normal_booking_id = create_body.get("data", {}).get("id") if create_body.get("data") else None
    _record("2_normal_booking", http=sc, code=create_body.get("code"), status=normal_status, booking_id=normal_booking_id, message=create_body.get("message"), slot=(ns, ne))
    print(f"[2] 普通预约创建: http={sc} code={create_body.get('code')} status={normal_status} id={normal_booking_id} slot={ns}~{ne}")

    # ---- 流程 3：特殊预约创建（venue 56 命中 SPECIAL_EQUIPMENT，动态选时段）----
    ss, se = _find_slot(avail_items, VENUE_SPECIAL, hour_hint=14)
    payload_special = {"venue_id": VENUE_SPECIAL, "start_at": ss, "end_at": se, "expected_participants": 10, "requested_equipment": ["PROFESSIONAL_AUDIO"]}
    sc, special_body = _post("/api/bookings", stu_token, payload_special)
    special_status = special_body.get("data", {}).get("status") if special_body.get("data") else None
    special_booking_id = special_body.get("data", {}).get("id") if special_body.get("data") else None
    matched_rules = special_body.get("data", {}).get("matched_rules")
    _record("3_special_booking", http=sc, code=special_body.get("code"), status=special_status, booking_id=special_booking_id, matched=bool(matched_rules), message=special_body.get("message"), slot=(ss, se))
    print(f"[3] 特殊预约创建: http={sc} code={special_body.get('code')} status={special_status} id={special_booking_id} matched={matched_rules} slot={ss}~{se}")

    # ---- 流程 4：我的预约列表 + 详情 ----
    sc, list_body = _get("/api/bookings", stu_token, {"page": 1, "page_size": 20})
    list_total = list_body.get("data", {}).get("total")
    _record("4_my_bookings_list", http=sc, code=list_body.get("code"), total=list_total)
    print(f"[4] 我的预约列表: http={sc} code={list_body.get('code')} total={list_total}")

    sc, detail_body = _get(f"/api/bookings/{normal_booking_id}", stu_token)
    detail_status = detail_body.get("data", {}).get("status")
    _record("4_booking_detail", http=sc, code=detail_body.get("code"), status=detail_status)
    print(f"[4] 预约详情: http={sc} code={detail_body.get('code')} status={detail_status}")

    # ---- 流程 5：取消预约（普通预约，≥30min 不扣分）----
    sc, cancel_body = _post(f"/api/bookings/{normal_booking_id}/cancel", stu_token)
    _record("5_cancel_booking", http=sc, code=cancel_body.get("code"), status=cancel_body.get("data", {}).get("status"), deduction=cancel_body.get("data", {}).get("credit_deduction"))
    print(f"[5] 取消预约: http={sc} code={cancel_body.get('code')} status={cancel_body.get('data', {}).get('status')} 扣分={cancel_body.get('data', {}).get('credit_deduction')}")

    # ---- 流程 6：提前结束（S48T 学生 A 的 CHECKED_IN fixture）----
    # 读取数据清单拿到 CHECKED_IN 预约 id 和学生账号
    data_file = f"perf/s48_data_{RUN_ID}.json"
    with open(data_file, encoding="utf-8") as f:
        s48 = json.load(f)
    checked_in_id = s48["checked_in_booking"]["id"]
    stu_a_no = s48["students"]["stu_a"]["student_no"]

    sc, login_a_body = _login(stu_a_no, TEST_PASSWORD)
    stu_a_token = login_a_body.get("data", {}).get("token")
    _record("6_finish_login", http=sc, code=login_a_body.get("code"))

    sc, finish_body = _post(f"/api/bookings/{checked_in_id}/finish", stu_a_token)
    _record("6_finish_booking", http=sc, code=finish_body.get("code"), status=finish_body.get("data", {}).get("status"), credit_added=finish_body.get("data", {}).get("credit_added"))
    print(f"[6] 提前结束: http={sc} code={finish_body.get('code')} status={finish_body.get('data', {}).get('status')} +{finish_body.get('data', {}).get('credit_added')}分")

    # ---- 流程 7：审批（通过 + 拒绝）----
    # 管理员登录
    sc, admin_body = _login(*DEV_COLLEGE_ADMIN)
    admin_token = admin_body.get("data", {}).get("token")
    _record("7_admin_login", http=sc, code=admin_body.get("code"))

    # 待审批列表
    sc, pending_body = _get("/api/admin/bookings/pending", admin_token, {"page": 1, "page_size": 50})
    pending_total = pending_body.get("data", {}).get("total")
    _record("7_pending_list", http=sc, code=pending_body.get("code"), total=pending_total)
    print(f"[7] 待审批列表: http={sc} code={pending_body.get('code')} total={pending_total}")

    # 审批通过（特殊预约）
    sc, approve_body = _post(f"/api/admin/bookings/{special_booking_id}/approve", admin_token, {"decision": "APPROVE", "comment": "S4-8 联调测试审批通过"})
    approve_status = approve_body.get("data", {}).get("status")
    _record("7_approve", http=sc, code=approve_body.get("code"), status=approve_status, approver=approve_body.get("data", {}).get("approver_name"))
    print(f"[7] 审批通过: http={sc} code={approve_body.get('code')} status={approve_status} approver={approve_body.get('data', {}).get('approver_name')}")

    # 学生端审批结果回显
    sc, stu_view = _get(f"/api/bookings/{special_booking_id}", stu_token)
    stu_view_status = stu_view.get("data", {}).get("status")
    stu_view_approved_by = stu_view.get("data", {}).get("approved_by")
    _record("7_student_reflect", http=sc, code=stu_view.get("code"), status=stu_view_status, approved_by=stu_view_approved_by)
    print(f"[7] 学生端回显: http={sc} code={stu_view.get('code')} status={stu_view_status} approved_by={stu_view_approved_by}")

    # ---- 流程 8：审批拒绝（第二条特殊预约）----
    # 用 S48T 学生 A 再创建一条特殊预约（动态选另一时段），然后拒绝
    ss2, se2 = _find_slot(avail_items, VENUE_SPECIAL, hour_hint=15)
    sc, special2_body = _post("/api/bookings", stu_a_token, {"venue_id": VENUE_SPECIAL, "start_at": ss2, "end_at": se2, "expected_participants": 10, "requested_equipment": ["PROFESSIONAL_AUDIO"]})
    special2_id = special2_body.get("data", {}).get("id") if special2_body.get("data") else None
    special2_status = special2_body.get("data", {}).get("status") if special2_body.get("data") else None
    _record("8_special2_create", http=sc, code=special2_body.get("code"), status=special2_status, booking_id=special2_id, message=special2_body.get("message"), slot=(ss2, se2))
    print(f"[8] 第二条特殊预约: http={sc} code={special2_body.get('code')} status={special2_status} id={special2_id} slot={ss2}~{se2}")

    sc, reject_body = _post(f"/api/admin/bookings/{special2_id}/approve", admin_token, {"decision": "REJECT", "comment": "S4-8 联调测试审批拒绝"})
    reject_status = reject_body.get("data", {}).get("status")
    _record("8_reject", http=sc, code=reject_body.get("code"), status=reject_status)
    print(f"[8] 审批拒绝: http={sc} code={reject_body.get('code')} status={reject_status}")

    sc, stu_view2 = _get(f"/api/bookings/{special2_id}", stu_a_token)
    _record("8_student_reflect_reject", http=sc, code=stu_view2.get("code"), status=stu_view2.get("data", {}).get("status"))
    print(f"[8] 学生端拒绝回显: http={sc} code={stu_view2.get('code')} status={stu_view2.get('data', {}).get('status')}")

    # ---- 流程 9：数据隔离与越权 ----
    # 学生 B 尝试访问学生 A 的预约 → 应 404
    sc, xview = _get(f"/api/bookings/{checked_in_id}", stu_token)
    _record("9_isolation_cross_user", http=sc, code=xview.get("code"))
    print(f"[9] 越权访问他人预约: http={sc} code={xview.get('code')}")

    # 学生访问审批接口 → 403
    sc, xapprove = _post(f"/api/admin/bookings/{special_booking_id}/approve", stu_token, {"decision": "APPROVE"})
    _record("9_student_admin_403", http=sc, code=xapprove.get("code"))
    print(f"[9] 学生调用审批接口: http={sc} code={xapprove.get('code')}")

    # 无 token 访问 → 401
    sc, noauth = _get("/api/bookings")
    _record("9_no_auth_401", http=sc, code=noauth.get("code"))
    print(f"[9] 无token访问: http={sc} code={noauth.get('code')}")

    print("\n\n=== 联调结果汇总 ===")
    print(json.dumps(_results, ensure_ascii=False, indent=2))

    # 输出预约 ID 清单供清理
    print("\n=== 本轮创建的预约（供人工验证后清理）===")
    print(f"普通预约(已取消): id={normal_booking_id}")
    print(f"特殊预约(已通过): id={special_booking_id}")
    print(f"特殊预约(已拒绝): id={special2_id}")
    print(f"CHECKED_IN(已结束): id={checked_in_id}")


if __name__ == "__main__":
    main()
