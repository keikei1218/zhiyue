"""S4-7-2 性能基准测试（真实 Uvicorn + 真实 MySQL）。

测量协议：
- 先预热（warmup）若干请求，再正式采样 >= 100 次；
- 记录 P50 / P95 / P99 / max / 成功率 / 失败码；
- 全程真实 httpx HTTP 请求，记录真实端到端耗时（含网络+服务端+DB）；
- 空档查询用现有 100 场地 + 10004 预约数据，日期选 72h 窗口内；
- 预约提交用独立测试用户 + 互不冲突的合法预约场景。

用法（需先启动 uvicorn）：
  python perf/test_perf.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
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
)
from app.core.time_utils import now_shanghai  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.models.booking import Booking  # noqa: E402

# 性能测量参数
WARMUP = 20        # 预热请求数
SAMPLES = 100      # 正式采样数


def _percentiles(latencies: list[float]):
    """返回 P50 / P95 / P99 / max。"""
    if not latencies:
        return {}
    s = sorted(latencies)
    def p(q):
        idx = int(round((len(s) - 1) * q))
        return round(s[idx], 3)
    return {
        "count": len(s),
        "p50": p(0.50),
        "p95": p(0.95),
        "p99": p(0.99),
        "max": round(max(s), 3),
        "min": round(min(s), 3),
        "mean": round(statistics.mean(s), 3),
    }


def _measure(fn, *, warmup: int = WARMUP, samples: int = SAMPLES, label: str):
    """预热 + 正式采样，返回延迟统计。fn 返回 (http_status, json_body)。"""
    # 预热
    for _ in range(warmup):
        fn()
    # 正式采样
    latencies = []
    ok = 0
    fail_codes = {}
    for _ in range(samples):
        t0 = time.perf_counter()
        sc, body = fn()
        lat = (time.perf_counter() - t0) * 1000  # ms
        latencies.append(lat)
        if body.get("code") == 0:
            ok += 1
        else:
            code = body.get("code")
            fail_codes[code] = fail_codes.get(code, 0) + 1
    stats = _percentiles(latencies)
    stats["ok"] = ok
    stats["fail_codes"] = fail_codes
    print(f"\n[{label}]")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return stats


# --------------------------------------------------------------------------
# 场景 1：空档查询性能
# --------------------------------------------------------------------------
def perf_available():
    print("\n=== 空档查询 GET /api/venues/available ===")
    now = now_shanghai()
    # 有结果场景：明天（有大量空档）
    day1 = (now + timedelta(days=1)).date()
    # 结果较少场景：后天（已被大量预约占满）
    day2 = (now + timedelta(days=2)).date()

    def query(date_str, page_size=20):
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.get(f"/api/venues/available", params={"date": date_str, "page": 1, "page_size": page_size})
            return r.status_code, r.json()

    result = {}
    result["date_plus1"] = _measure(lambda: query(day1.isoformat()), label="空档查询 day+1（有结果）")
    result["date_plus2"] = _measure(lambda: query(day2.isoformat()), label="空档查询 day+2（结果少）")
    # 大 page_size（压力更大）
    result["page_size_100"] = _measure(
        lambda: query(day1.isoformat(), page_size=100), label="空档查询 page_size=100"
    )
    return result


# --------------------------------------------------------------------------
# 场景 2：预约提交性能
# --------------------------------------------------------------------------
def perf_booking_create():
    print("\n=== 预约提交 POST /api/bookings ===")
    # 准备独立测试用户（每个请求用不同用户，避免配额上限 2 条干扰）
    n_users = WARMUP + SAMPLES
    users = create_test_users(n_users)
    tokens = [http_login(u["student_no"]) for u in users]

    # 多个场地，避免同槽冲突（每个用户独立场地）
    venue_ids = []
    for i in range(n_users):
        venue_ids.append(create_test_venue(f"PERF{i:03d}"))

    day = (now_shanghai() + timedelta(days=2)).date()

    def create(idx):
        payload = {
            "venue_id": venue_ids[idx],
            "start_at": fmt(at(day, 10)),
            "end_at": fmt(at(day, 11)),
        }
        with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
            r = c.post("/api/bookings", json=payload, headers={"Authorization": f"Bearer {tokens[idx]}"})
            return r.status_code, r.json()

    idx_counter = [0]

    def next_create():
        i = idx_counter[0]
        idx_counter[0] += 1
        return create(i)

    # 记录成功预约 ID 用于精确清理
    created_ids = []

    def tracked_create():
        sc, body = next_create()
        if body.get("code") == 0:
            created_ids.append(body["data"]["id"])
        return sc, body

    stats = _measure(tracked_create, label="预约提交（合法创建，独立用户+独立场地）")
    stats["created_ids_count"] = len(created_ids)
    print(f"  成功创建预约数={len(created_ids)}")
    return stats, created_ids, venue_ids, users


def main():
    print(f"RUN_ID={RUN_ID} BASE_URL={BASE_URL}")
    print(f"预热={WARMUP} 采样={SAMPLES}")

    available_result = perf_available()
    booking_result, created_ids, venue_ids, users = perf_booking_create()

    print("\n\n=== 汇总 ===")
    summary = {
        "run_id": RUN_ID,
        "available": available_result,
        "booking_create": booking_result,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    # 把结果写到文件，供清理脚本/报告使用
    with open(f"perf/results_{RUN_ID}.json", "w", encoding="utf-8") as f:
        json.dump({
            "run_id": RUN_ID,
            "available": available_result,
            "booking_create": booking_result,
            "created_booking_ids": created_ids,
            "venue_ids": venue_ids,
            "user_ids": [u["id"] for u in users],
        }, f, ensure_ascii=False, indent=2)
    print(f"\n结果已写入 perf/results_{RUN_ID}.json")


if __name__ == "__main__":
    main()
