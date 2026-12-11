"""管理端场地利用率统计服务（阶段七 7-F）。

只读计算，不写库、不修改任何预约/信用/审计数据。

利用率口径（对齐 API_CONTRACT_V1.md 10.1 节）：
    利用率 = 统计周期内有效预约时长 / 统计周期内场地开放时长

计算规则（本轮明确约定的保守口径，详见 docs/S7_UTILIZATION_API_REPORT.md）：
- 分母：按场地 venue_hours 展开统计周期内的开放时长（分钟）。
  - weekday 0=周一…6=周日；具体星期配置优先于 weekday IS NULL 通用配置；
  - 同一场地同一天的多条开放区间先合并，避免重叠重复累计；
  - close_time <= open_time 的规则视为跨天/无效，本轮保守跳过（不猜测跨天语义）；
  - 分子与分母都只统计与 [start_date, end_date] 闭区间相交的部分。
- 分子：有效预约时长（分钟）。有效状态 = PENDING_APPROVAL / PENDING_CHECKIN /
  CHECKED_IN / COMPLETED（排除 CANCELLED / REJECTED / NO_SHOW）。
  - 预约时长只取与统计周期的交集；
  - 预约时长进一步裁剪到场地开放时段内（不把开放时间之外的预约计入）。
- 无开放规则或开放时长为 0 时，utilization 返回 0，不产生除零错误。
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Iterable

from sqlalchemy.orm import Session

from app.core.time_utils import to_shanghai_naive
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
)
from app.models.venue import Venue, VenueHours

logger = logging.getLogger("app.utilization")

# 有效预约状态：排除已取消、已拒绝、爽约。
EFFECTIVE_BOOKING_STATUSES: tuple[str, ...] = (
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
)


def _minutes(t) -> int:
    return t.hour * 60 + t.minute


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """合并重叠或首尾紧邻的分钟区间，避免分母重复累计。"""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _open_minutes_for_day(hours: list[VenueHours], weekday: int) -> int:
    """某场地在某个星期几的开放分钟数（合并重叠区间后）。"""
    specific = [h for h in hours if h.weekday == weekday]
    chosen = specific if specific else [h for h in hours if h.weekday is None]
    if not chosen:
        return 0

    intervals: list[tuple[int, int]] = []
    for h in chosen:
        start, end = _minutes(h.open_time), _minutes(h.close_time)
        # close_time <= open_time 视为跨天/无效规则，本轮保守跳过。
        if end > start:
            intervals.append((start, end))
    merged = _merge_intervals(intervals)
    return sum(end - start for start, end in merged)


def _iter_days(start: date, end: date) -> Iterable[date]:
    """闭区间 [start, end] 内的每一天。"""
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def open_minutes_in_range(hours: list[VenueHours], start: date, end: date) -> int:
    """统计周期 [start, end] 内的开放总分钟数（逐日累加）。"""
    total = 0
    for day in _iter_days(start, end):
        total += _open_minutes_for_day(hours, day.weekday())
    return total


def _clamp_to_open(
    booking_start: datetime, booking_end: datetime, hours: list[VenueHours]
) -> int:
    """返回预约与「当天开放时段」相交的有效分钟数。

    预约可能跨天，逐天裁剪：每一天取 [booking, 当天开放区间] 的交集并累加。
    开放区间按分钟刻度合并后判断重叠。
    """
    if booking_end <= booking_start:
        return 0

    total = 0
    day_cursor = datetime(booking_start.year, booking_start.month, booking_start.day)
    while day_cursor < booking_end:
        day_end = day_cursor + timedelta(days=1)
        seg_start = max(booking_start, day_cursor)
        seg_end = min(booking_end, day_end)

        # 预约段在当天内的分钟偏移（相对 day_cursor，半开区间 [0, 1440]）。
        seg_start_min = int((seg_start - day_cursor).total_seconds() // 60)
        seg_end_min = int((seg_end - day_cursor).total_seconds() // 60)

        weekday = day_cursor.weekday()
        specific = [h for h in hours if h.weekday == weekday]
        chosen = specific if specific else [h for h in hours if h.weekday is None]
        intervals: list[tuple[int, int]] = []
        for h in chosen:
            s, e = _minutes(h.open_time), _minutes(h.close_time)
            if e > s:
                intervals.append((s, e))
        merged = _merge_intervals(intervals)

        for o_start, o_end in merged:
            overlap = min(seg_end_min, o_end) - max(seg_start_min, o_start)
            if overlap > 0:
                total += overlap

        day_cursor = day_end

    return total


def compute_venue_utilization(
    venue: Venue,
    hours: list[VenueHours],
    bookings: list[Booking],
    start: date,
    end: date,
) -> tuple[float, int, int]:
    """计算单个场地的利用率。

    返回 (utilization, booked_minutes, open_minutes)。
    """
    open_min = open_minutes_in_range(hours, start, end)

    booked_min = 0
    range_start = datetime(start.year, start.month, start.day)
    range_end = datetime(end.year, end.month, end.day) + timedelta(days=1)

    for b in bookings:
        if b.status not in EFFECTIVE_BOOKING_STATUSES:
            continue
        bs = to_shanghai_naive(b.start_at)
        be = to_shanghai_naive(b.end_at)
        if be <= bs:
            continue
        # 只取与统计周期相交的部分。
        seg_start = max(bs, range_start)
        seg_end = min(be, range_end)
        if seg_end <= seg_start:
            continue
        # 裁剪到开放时段内。
        booked_min += _clamp_to_open(seg_start, seg_end, hours)

    utilization = round(booked_min / open_min, 4) if open_min > 0 else 0.0
    return utilization, booked_min, open_min


def query_utilization(
    db: Session,
    *,
    venue_ids: list[int],
    start: date,
    end: date,
) -> dict:
    """计算指定场地集合的利用率汇总。

    venue_ids 为空时返回全 0 汇总。真实数据来自 MySQL。
    """
    if not venue_ids:
        return {
            "utilization": 0.0,
            "total_booked_minutes": 0,
            "total_open_minutes": 0,
            "by_venue": [],
        }

    venues = db.query(Venue).filter(Venue.id.in_(venue_ids)).all()
    venue_map = {v.id: v for v in venues}

    hours_map: dict[int, list[VenueHours]] = {vid: [] for vid in venue_ids}
    for h in db.query(VenueHours).filter(VenueHours.venue_id.in_(venue_ids)).all():
        hours_map.setdefault(h.venue_id, []).append(h)

    range_start = datetime(start.year, start.month, start.day)
    range_end = datetime(end.year, end.month, end.day) + timedelta(days=1)
    bookings = (
        db.query(Booking)
        .filter(
            Booking.venue_id.in_(venue_ids),
            Booking.start_at < range_end,
            Booking.end_at > range_start,
        )
        .all()
    )
    booking_map: dict[int, list[Booking]] = {vid: [] for vid in venue_ids}
    for b in bookings:
        booking_map.setdefault(b.venue_id, []).append(b)

    by_venue: list[dict] = []
    total_booked = 0
    total_open = 0
    for vid in venue_ids:
        venue = venue_map.get(vid)
        if venue is None:
            continue
        util, booked, open_min = compute_venue_utilization(
            venue, hours_map.get(vid, []), booking_map.get(vid, []), start, end
        )
        total_booked += booked
        total_open += open_min
        by_venue.append(
            {
                "venue_id": vid,
                "venue_name": venue.display_name or venue.name,
                "utilization": util,
                "total_booked_minutes": booked,
                "total_open_minutes": open_min,
            }
        )

    overall = round(total_booked / total_open, 4) if total_open > 0 else 0.0
    return {
        "utilization": overall,
        "total_booked_minutes": total_booked,
        "total_open_minutes": total_open,
        "by_venue": by_venue,
    }
