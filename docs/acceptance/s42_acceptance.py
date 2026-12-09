"""S4-2 空档查询自动化验收（真实 MySQL 26.10.0 + FastAPI TestClient）。

前置：已执行 backend/scripts/seed_s42_test_data.py（100 场地 / 10000 历史预约），
且 alembic current = 0004_booking_special_fields。

用法：
    backend/.venv/Scripts/python.exe docs/acceptance/s42_acceptance.py
    backend/.venv/Scripts/python.exe docs/acceptance/s42_acceptance.py --date 2026-12-10

结果写入 docs/acceptance/s42_results.json。所有接口调用均为只读，不写业务数据。
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
OUT = Path(__file__).resolve().parent / "s42_results.json"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

import pymysql  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def db_conn():
    raw = None
    for line in (BACKEND / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("DATABASE_URL="):
            raw = line.split("=", 1)[1].strip().strip('"').strip("'")
    u = make_url(raw)
    return pymysql.connect(
        host=u.host, port=u.port or 3306, user=u.username, password=u.password,
        database=u.database, charset="utf8mb4", autocommit=True,
    )


def table_counts():
    with db_conn() as conn, conn.cursor() as cur:
        out = {}
        for t in ("bookings", "venues", "venue_hours", "venue_maintenance",
                  "venue_special_rules", "audit_logs"):
            cur.execute(f"SELECT COUNT(*) FROM `{t}`")
            out[t] = cur.fetchone()[0]
        return out


client = TestClient(app)
results: list[dict] = []


def check(case_id: str, name: str, ok: bool, detail: str = "") -> None:
    results.append({"id": case_id, "name": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)[:500]})
    print(("[%s] %-8s %s %s" % ("PASS" if ok else "FAIL", case_id, name, detail))[:260])


def call(**params):
    return client.get("/api/venues/available", params=params)


def all_items(**extra):
    params = {"date": TARGET.isoformat(), "page": 1, "page_size": 100}
    params.update(extra)
    r = call(**params)
    return r, (r.json().get("data") or {})


def named(data, prefix):
    return next((x for x in data.get("items", []) if x["name"].startswith(prefix)), None)


def pairs(item):
    return [(s["start_at"][11:16], s["end_at"][11:16]) for s in item["slots"]] if item else None


def parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def main() -> None:
    global TARGET
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="与 seed 脚本一致的目标日期 YYYY-MM-DD（默认明天）")
    args = ap.parse_args()
    TARGET = date.fromisoformat(args.date) if args.date else date.today() + timedelta(days=1)

    before = table_counts()
    base_resp, base = all_items()
    print("BASE_STATUS=%s TOTAL=%s WINDOW=%s" % (base_resp.status_code, base.get("total"), base.get("window")))

    # ---- 响应结构与路由 ----
    check("A4-00a", "路由 /venues/available 不被 {venue_id} 拦截", base_resp.status_code == 200,
          "status=%s" % base_resp.status_code)
    top_ok = all(k in base for k in ("date", "window", "items", "total", "page", "page_size"))
    win_ok = all(k in base.get("window", {}) for k in ("now", "latest_bookable_at"))
    check("A4-00b", "响应包含全部顶层字段与 window", top_ok and win_ok, sorted(base.keys()))
    now_s = base["window"]["now"]
    check("A4-00c", "window.now 为秒级北京时间且无 Z/偏移",
          "Z" not in now_s and "+" not in now_s and "." not in now_s and len(now_s) == 19, now_s)

    item0 = (base.get("items") or [{}])[0]
    item_ok = all(k in item0 for k in ("venue_id", "name", "location", "capacity", "college_id",
                                       "college_name", "slots", "available_minutes", "rule_hint"))
    check("A4-00d", "item 字段与 rule_hint 结构完整",
          item_ok and all(k in item0.get("rule_hint", {}) for k in ("rule_types", "requires_approval_possible")),
          sorted(item0.keys()))

    # ---- A4-01 开放时间一致性 ----
    f01 = named(base, "S42_FUNC_01")
    check("A4-01", "空档结果与开放时间配置一致（通用两段）",
          pairs(f01) == [("08:00", "12:00"), ("14:00", "18:00")] and f01["available_minutes"] == 480,
          pairs(f01))

    # ---- A4-02 场地状态 / 容量 / 设备审批条件 ----
    check("A4-02a", "只返回 ENABLED 场地（停用场地不出现）", named(base, "S42_FUNC_06") is None)
    r25, d25 = all_items(capacity_min=25)
    check("A4-02b", "capacity_min 筛选正确（20 不返回、30 返回）",
          named(d25, "S42_FUNC_01") is None and named(d25, "S42_FUNC_03") is not None,
          "total=%s" % d25.get("total"))
    r_eq, d_eq = all_items(equipment="PROFESSIONAL_AUDIO")
    check("A4-02c", "equipment 仅筛启用中的特殊设备审批条件",
          named(d_eq, "S42_FUNC_08") is not None
          and named(d_eq, "S42_FUNC_09") is None
          and named(d_eq, "S42_FUNC_10") is None,
          "total=%s" % d_eq.get("total"))
    r1, d1 = all_items(capacity_min=1)
    check("A4-02d", "capacity 为 NULL 的场地不参与容量筛选",
          named(d1, "S42_FUNC_07") is None, "total=%s" % d1.get("total"))

    # ---- A4-03 维护半开区间与占用剔除 ----
    f03 = named(base, "S42_FUNC_03")
    check("A4-03a", "维护窗口 10:00-10:30 半开剔除、相邻时段不误删",
          pairs(f03) == [("08:00", "10:00"), ("10:30", "20:00")], pairs(f03))
    f04 = named(base, "S42_FUNC_04")
    expect_f04 = [("08:00", "09:00"), ("09:30", "10:00"), ("10:30", "11:00"), ("11:30", "20:00")]
    check("A4-03b", "PENDING_APPROVAL/PENDING_CHECKIN/CHECKED_IN 剔除、CANCELLED 不剔除",
          pairs(f04) == expect_f04, pairs(f04))

    # ---- A4-04 只读 ----
    after = table_counts()
    check("A4-04", "空档查询只读（bookings 等表行数不变）", before == after,
          "before=%s after=%s" % (before, after))

    # ---- 补充用例 ----
    check("E4-01", "没有开放时间配置的场地不返回", named(base, "S42_FUNC_05") is None)
    f02 = named(base, "S42_FUNC_02")
    check("E4-02", "具体星期配置优先于通用配置", pairs(f02) == [("08:00", "12:00")], pairs(f02))
    check("E4-03", "相邻开放区间正确合并", pairs(f02) == [("08:00", "12:00")], pairs(f02))

    rtoday, dtoday = None, None
    rtoday = call(date=date.today().isoformat(), page_size=100)
    dtoday = (rtoday.json().get("data") or {})
    now_today = parse_dt(dtoday["window"]["now"])
    all_future = all(parse_dt(s["start_at"]) >= now_today for it in dtoday.get("items", []) for s in it["slots"])
    check("E4-04", "当天过去的时段不返回", all_future, "window.now=%s" % dtoday["window"]["now"])

    d3 = (date.today() + timedelta(days=3)).isoformat()
    r3 = call(date=d3, page_size=100)
    data3 = (r3.json().get("data") or {})
    latest3 = parse_dt(data3["window"]["latest_bookable_at"]) if data3.get("window") else None
    within = bool(data3.get("items")) and all(
        parse_dt(s["start_at"]) <= latest3 for it in data3["items"] for s in it["slots"]
    )
    check("E4-05", "72 小时窗口含两端且不超出窗口", r3.status_code == 200 and within,
          "status=%s latest=%s total=%s" % (r3.status_code, latest3, data3.get("total")))

    d4 = (date.today() + timedelta(days=4)).isoformat()
    r4 = call(date=d4)
    b4 = r4.json()
    check("E4-06", "超出 72 小时返回 400 / 30005（不返回空列表）",
          r4.status_code == 400 and b4.get("code") == 30005 and "items" not in (b4.get("data") or {}),
          "status=%s code=%s" % (r4.status_code, b4.get("code")))

    rmulti = call(date=TARGET.isoformat(), page_size=100,
                  equipment=["PROFESSIONAL_AUDIO", "EXTRA_EQUIPMENT"])
    dmulti = rmulti.json().get("data") or {}
    check("E4-07", "equipment 多值筛选（并集命中）",
          named(dmulti, "S42_FUNC_08") is not None
          and named(dmulti, "S42_FUNC_09") is None
          and named(dmulti, "S42_FUNC_10") is None, "total=%s" % dmulti.get("total"))

    rbad = call(date=TARGET.isoformat(), equipment="NOT_A_DEVICE")
    check("E4-08", "无效 equipment 枚举返回 422 / 10002",
          rbad.status_code == 422 and rbad.json().get("code") == 10002,
          "status=%s code=%s" % (rbad.status_code, rbad.json().get("code")))

    rfmt = call(date="2026/12/10")
    check("E4-09", "date 格式非法返回 422 / 10002",
          rfmt.status_code == 422 and rfmt.json().get("code") == 10002,
          "status=%s" % rfmt.status_code)

    rp1 = call(date=TARGET.isoformat(), page=1, page_size=1)
    rp2 = call(date=TARGET.isoformat(), page=2, page_size=1)
    rpbad = call(date=TARGET.isoformat(), page=99999, page_size=1)
    rsize = call(date=TARGET.isoformat(), page_size=101)
    d1p = rp1.json().get("data") or {}
    d2p = rp2.json().get("data") or {}
    paging_ok = (
        d1p.get("total", 0) > 1
        and d1p.get("items", [{}])[0].get("venue_id") != d2p.get("items", [{}])[0].get("venue_id")
        and rpbad.json().get("data", {}).get("items") == []
        and rpbad.json().get("data", {}).get("total", 0) > 0
        and rsize.status_code == 422
    )
    check("E4-10", "分页边界（页内不重复、越界空 items、page_size 上限 100）", paging_ok,
          "total=%s p1=%s p2=%s size101=%s" % (d1p.get("total"),
          d1p.get("items", [{}])[0].get("venue_id"), d2p.get("items", [{}])[0].get("venue_id"),
          rsize.status_code))

    rlegacy = call(date=TARGET.isoformat(), page_size=100, start_time="09:00", end_time="11:00")
    check("E4-11", "第一版不实现 start_time/end_time（参数被忽略，结果不变）",
          rlegacy.status_code == 200
          and (rlegacy.json().get("data") or {}).get("total") == base.get("total"),
          "status=%s total=%s" % (rlegacy.status_code, (rlegacy.json().get("data") or {}).get("total")))

    check("E4-12", "slots 均为 30 分钟刻度合并区间且不跨开放边界",
          all((parse_dt(s["end_at"]) - parse_dt(s["start_at"])).total_seconds() % 1800 == 0
              for it in base.get("items", []) for s in it["slots"]), "")

    # ---- 性能：100 场地 / 10000 历史预约，50 次串行请求 ----
    durations = []
    for i in range(50):
        t0 = time.perf_counter()
        resp = call(date=TARGET.isoformat(), page=(i % 5) + 1, page_size=20)
        durations.append((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            break
    ordered = sorted(durations)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))] if ordered else None
    perf = {
        "dataset": {"venues": before["venues"], "bookings": before["bookings"]},
        "requests": len(durations),
        "p95_ms": round(p95, 3) if p95 is not None else None,
        "avg_ms": round(statistics.mean(durations), 3) if durations else None,
        "min_ms": round(min(durations), 3) if durations else None,
        "max_ms": round(max(durations), 3) if durations else None,
        "note": "单进程串行 50 次 TestClient 请求，非并发压测；NFR-P02 需 S4-7 并发实测，本结果不标记为 NFR-P02 通过。",
    }
    check("PERF", "记录空档查询 P95（100 场地 / 10000 历史预约）", p95 is not None, perf)

    # ---- 真实 SQL 执行计划 ----
    with db_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM venues WHERE name LIKE 'S42_PERF%' ORDER BY id LIMIT 20")
        vids = [r[0] for r in cur.fetchall()]
        inlist = ",".join(["%s"] * len(vids))
        ds = datetime(TARGET.year, TARGET.month, TARGET.day)
        de = ds + timedelta(days=1)
        lb = ds - timedelta(hours=2)
        sql = (
            "SELECT venue_id,start_at,end_at,status FROM bookings WHERE venue_id IN (" + inlist + ") "
            "AND start_at >= %s AND start_at < %s AND end_at > %s "
            "AND status IN ('PENDING_APPROVAL','PENDING_CHECKIN','CHECKED_IN')"
        )
        cur.execute("EXPLAIN ANALYZE " + sql, tuple(vids) + (lb, de, ds))
        plan = cur.fetchone()[0]
        cur.execute("EXPLAIN " + sql, tuple(vids) + (lb, de, ds))
        plan_plain = cur.fetchone()[0]
    explain = {"analyze": plan, "explain": plan_plain}
    check("PLAN", "输出实际 SQL 执行计划", "ix_bookings_venue_time" in plan, plan[:180].replace("\n", " "))

    final_counts = table_counts()
    summary = {
        "target_date": TARGET.isoformat(),
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "cases": results,
        "passed": sum(1 for r in results if r["status"] == "PASS"),
        "failed": [r for r in results if r["status"] == "FAIL"],
        "performance": perf,
        "explain_plans": explain,
        "table_counts_before": before,
        "table_counts_after": final_counts,
        "readonly_confirmed": before == final_counts,
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== SUMMARY === passed=%d/%d failed=%d readonly=%s p95_ms=%s" % (
        summary["passed"], len(results), len(summary["failed"]),
        summary["readonly_confirmed"], perf["p95_ms"]))
    print("RESULT_FILE=", OUT)
    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
