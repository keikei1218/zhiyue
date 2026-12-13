"""S4-2 空档查询可重复测试数据（100 个场地 / 10000 条历史预约 + 功能场景）。

用法：
    backend/.venv/Scripts/python.exe backend/scripts/seed_s42_test_data.py
    backend/.venv/Scripts/python.exe backend/scripts/seed_s42_test_data.py --date 2026-12-11

幂等：按 venues.name 前缀 ``S42_`` 与 bookings.booking_no 前缀 ``S42`` 先清理后重建，
可反复执行；不会触碰 seed 的 DEV 账号、DEV 场地及其审计日志。

数据分组：
- 90 个 S42_PERF_xxx 场地：承载 10000 条历史预约，用于查询计划与 P95 测量。
- 10 个 S42_FUNC_xx 场地：精确构造 A4-01~A4-04 及补充用例所需的开放时间、
  维护边界、三类活跃占用、停用场地、NULL 容量、特殊设备审批规则等。
所有时间均为北京时间墙钟（naive datetime），与线上口径一致。
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pymysql
from sqlalchemy.engine import make_url

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
VENUE_LIKE = "S42%"
BOOKING_LIKE = "S42%"

ACTIVE = ("PENDING_APPROVAL", "PENDING_CHECKIN", "CHECKED_IN")
HISTORY_STATUSES = (
    "COMPLETED", "CANCELLED", "NO_SHOW", "REJECTED",
    "PENDING_APPROVAL", "PENDING_CHECKIN", "CHECKED_IN",
)
HISTORY_WEIGHTS = (60, 20, 5, 5, 3, 5, 2)


def connect():
    raw = None
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("DATABASE_URL="):
            raw = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not raw:
        raise RuntimeError("backend/.env 缺少 DATABASE_URL")
    u = make_url(raw)
    return pymysql.connect(
        host=u.host, port=u.port or 3306, user=u.username, password=u.password,
        database=u.database, charset="utf8mb4", autocommit=False,
    )


def wall(d: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(d.year, d.month, d.day, h, m)


def cleanup(cur) -> None:
    cur.execute(
        "DELETE FROM booking_checkins WHERE booking_id IN "
        "(SELECT id FROM bookings WHERE booking_no LIKE %s)", (BOOKING_LIKE,)
    )
    cur.execute("DELETE FROM bookings WHERE booking_no LIKE %s", (BOOKING_LIKE,))
    sub = "SELECT id FROM venues WHERE name LIKE %s"
    for table in ("venue_hours", "venue_maintenance", "venue_special_rules"):
        cur.execute(
            f"DELETE FROM {table} WHERE venue_id IN ({sub})", (VENUE_LIKE,)
        )
    cur.execute("DELETE FROM venues WHERE name LIKE %s", (VENUE_LIKE,))


def add_venue(cur, name, status="ENABLED", capacity=20, college_id=1) -> int:
    cur.execute(
        "INSERT INTO venues (name, location, status, college_id, capacity, description) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (name, f"{name} 测试位置", status, college_id, capacity, "S4-2 可重复测试数据"),
    )
    return cur.lastrowid


def add_hours(cur, vid, weekday, open_hhmm, close_hhmm) -> None:
    cur.execute(
        "INSERT INTO venue_hours (venue_id, weekday, open_time, close_time) VALUES (%s,%s,%s,%s)",
        (vid, weekday, f"{open_hhmm}:00", f"{close_hhmm}:00"),
    )


def add_maintenance(cur, vid, start_at, end_at, reason) -> None:
    cur.execute(
        "INSERT INTO venue_maintenance (venue_id,start_at,end_at,reason) VALUES (%s,%s,%s,%s)",
        (vid, start_at, end_at, reason),
    )


def add_rule(cur, vid, rule_type, enabled, config) -> None:
    cur.execute(
        "INSERT INTO venue_special_rules (venue_id,rule_type,is_enabled,config) "
        "VALUES (%s,%s,%s,%s)",
        (vid, rule_type, 1 if enabled else 0, json.dumps(config, ensure_ascii=False)),
    )


def add_booking(cur, no, vid, start_at, end_at, status, user_id=1) -> None:
    cur.execute(
        "INSERT INTO bookings (booking_no,venue_id,user_id,start_at,end_at,status,created_at,updated_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (no, vid, user_id, start_at, end_at, status, start_at, start_at),
    )


def build(cur, target: date) -> dict:
    cleanup(cur)
    rng = random.Random(20261209)
    wd = target.weekday()  # 0=周一，与 venue_hours.weekday 一致

    perf_ids: list[int] = []
    for i in range(1, 91):
        cap = None if i % 7 == 0 else 10 + (i % 8) * 5
        vid = add_venue(cur, f"S42_PERF_{i:03d}", capacity=cap, college_id=1 if i % 2 else 2)
        perf_ids.append(vid)
        add_hours(cur, vid, None, "08:00", "22:00")
        if i % 3 == 0:  # 部分场地配置启用中的特殊设备审批条件
            add_rule(cur, vid, "SPECIAL_EQUIPMENT", True,
                     {"equipment_types": ["PROFESSIONAL_AUDIO" if i % 2 else "EXTRA_EQUIPMENT"]})
        if i % 5 == 0:  # 历史维护窗口，不落在 target 当天
            past = target - timedelta(days=7)
            add_maintenance(cur, vid, wall(past, "10:00"), wall(past, "11:00"), "历史维护")

    # ---- 10 个功能场景场地 ----
    f01 = add_venue(cur, "S42_FUNC_01_通用两段", capacity=20)
    add_hours(cur, f01, None, "08:00", "12:00")
    add_hours(cur, f01, None, "14:00", "18:00")

    f02 = add_venue(cur, "S42_FUNC_02_具体星期优先且相邻合并", capacity=20)
    add_hours(cur, f02, wd, "08:00", "10:00")
    add_hours(cur, f02, wd, "10:00", "12:00")
    add_hours(cur, f02, None, "09:00", "11:00")  # 混用配置：验证实现优先取具体星期

    f03 = add_venue(cur, "S42_FUNC_03_维护半开边界", capacity=30)
    add_hours(cur, f03, None, "08:00", "20:00")
    add_maintenance(cur, f03, wall(target, "10:00"), wall(target, "10:30"), "维护 10:00-10:30")

    f04 = add_venue(cur, "S42_FUNC_04_三类活跃占用", capacity=30)
    add_hours(cur, f04, None, "08:00", "20:00")
    for no, s, e, st in [
        ("S42F0001", "09:00", "09:30", "PENDING_APPROVAL"),
        ("S42F0002", "10:00", "10:30", "PENDING_CHECKIN"),
        ("S42F0003", "11:00", "11:30", "CHECKED_IN"),
        ("S42F0004", "12:00", "12:30", "CANCELLED"),  # 非活跃，不得剔除
    ]:
        add_booking(cur, no, f04, wall(target, s), wall(target, e), st)

    f05 = add_venue(cur, "S42_FUNC_05_无开放时间", capacity=20)  # 故意不配 hours
    f06 = add_venue(cur, "S42_FUNC_06_停用", status="DISABLED", capacity=20)
    add_hours(cur, f06, None, "08:00", "20:00")
    f07 = add_venue(cur, "S42_FUNC_07_容量未配置", capacity=None)
    add_hours(cur, f07, None, "08:00", "20:00")
    f08 = add_venue(cur, "S42_FUNC_08_设备审批规则启用", capacity=50)
    add_hours(cur, f08, None, "08:00", "20:00")
    add_rule(cur, f08, "SPECIAL_EQUIPMENT", True,
             {"equipment_types": ["PROFESSIONAL_AUDIO", "EXTRA_EQUIPMENT"]})
    f09 = add_venue(cur, "S42_FUNC_09_设备审批规则禁用", capacity=50)
    add_hours(cur, f09, None, "08:00", "20:00")
    add_rule(cur, f09, "SPECIAL_EQUIPMENT", False, {"equipment_types": ["PROFESSIONAL_AUDIO"]})
    f10 = add_venue(cur, "S42_FUNC_10_其他规则", capacity=40)
    add_hours(cur, f10, None, "08:00", "20:00")
    add_rule(cur, f10, "PARTICIPANTS_THRESHOLD", True, {"min_participants": 40})

    # ---- 10000 条历史预约（可重复随机） ----
    rows = []
    for i in range(1, 10001):
        vid = perf_ids[i % len(perf_ids)]
        status = rng.choices(HISTORY_STATUSES, weights=HISTORY_WEIGHTS, k=1)[0]
        if status in ACTIVE and i % 4 == 0:
            # 少量活跃预约落在目标日前后，使查询计划反映真实的当天冲突扫描
            d = target + timedelta(days=rng.choice([-1, 0, 1]))
        else:
            d = target - timedelta(days=rng.randint(1, 200))
        start = datetime(d.year, d.month, d.day, rng.randint(8, 20), rng.choice([0, 30]))
        end = start + timedelta(minutes=rng.choice([30, 60, 90, 120]))
        rows.append((f"S42P{i:06d}", vid, 1, start, end, status, start, start))
    for pos in range(0, len(rows), 1000):
        chunk = rows[pos:pos + 1000]
        cur.executemany(
            "INSERT INTO bookings (booking_no,venue_id,user_id,start_at,end_at,status,created_at,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", chunk,
        )

    counts = {}
    for t in ("venues", "venue_hours", "venue_maintenance", "venue_special_rules", "bookings"):
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        counts[t] = cur.fetchone()[0]
    return counts


def main() -> None:
    # 环境保护（fail-closed）：必须在任何数据库连接/写入之前执行。
    # production 或未显式声明环境时直接拒绝，防止测试数据写入正式库。
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
    from scripts.seed_guard import require_seed_env  # noqa: E402

    require_seed_env()

    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="功能场景的目标日期 YYYY-MM-DD（默认明天，处于 72h 窗口内）")
    args = ap.parse_args()
    target = date.fromisoformat(args.date) if args.date else date.today() + timedelta(days=1)
    conn = connect()
    try:
        with conn.cursor() as cur:
            counts = build(cur, target)
        conn.commit()
        print("S42_SEED_OK target_date=%s weekday=%s" % (target.isoformat(), target.weekday()))
        print("TABLE_COUNTS:", counts)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
