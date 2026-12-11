"""场地空档查询服务（S4-2-2）。

只读计算，不写库、不插入 Booking、不创建占位记录。计算口径与《API_CONTRACT_V2
草案》§2.3 以及未来预约创建的服务端校验保持一致：

1. venue_hours 开放时间；weekday 0=周一；具体星期配置优先于 weekday IS NULL 通用配置；
2. 相邻/重叠开放区间先合并；
3. 30 分钟刻度、半开区间 ``[start_at, end_at)``，不得跨越当天开放边界；
4. maintenance 与活跃预约用半开区间重叠判断剔除；
5. 活跃状态集合复用 models/booking_status.ACTIVE_BOOKING_STATUSES；
6. 72 小时窗口含两端 ``now <= slot_start <= now + 72h``；
7. 北京时间墙钟（naive datetime），不使用 UTC / toISOString 口径。

Q8（时间工具函数落位）仍待确认，本模块先内置局部 ``beijing_now()``，
不新建全局时间模块、不改动其他模块的时间处理。
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, joinedload

from app.core.special_rules import RULE_TYPE_SPECIAL_EQUIPMENT
from app.core.venue_catalog import PUBLICATION_PUBLISHED
from app.models.booking import Booking
from app.models.booking_status import ACTIVE_BOOKING_STATUSES
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_special_rule import VenueSpecialRule
from app.schemas.venue import VENUE_STATUS_ENABLED
from app.schemas.venue_availability import (
    AvailableData,
    AvailableVenueItem,
    RuleHint,
    SlotItem,
    WindowInfo,
)

_SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
_SLOT_MINUTES = 30
# 契约 30003：单次预约最长 120 分钟，且与当天重叠的预约不得跨天（30008）。
# 因此 start_at 不小于 day_start - 120min，可把范围下界交给 ix_bookings_venue_time，
# 同时保持与创建校验完全相同的半开区间重叠语义。
_MAX_BOOKING_MINUTES = 120


def beijing_now() -> datetime:
    """服务端当前北京时间墙钟（naive），秒级（不带微秒、不带 Z / 偏移）。"""
    return datetime.now(_SHANGHAI_TZ).replace(tzinfo=None, microsecond=0)


def _minutes(t) -> int:
    return t.hour * 60 + t.minute


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """合并重叠或首尾紧邻的分钟区间（相邻开放时间段合并）。"""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _slots_for_venue(
    *,
    day_start: datetime,
    now: datetime,
    latest: datetime,
    weekday: int,
    hours: list[VenueHours],
    maintenances: list[tuple[datetime, datetime]],
    bookings: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    """计算单个场地当天合并后的连续可预约区间。"""
    # 具体星期配置优先；没有具体配置才回退到 weekday IS NULL 的每天通用配置。
    specific = [h for h in hours if h.weekday == weekday]
    chosen = specific if specific else [h for h in hours if h.weekday is None]
    if not chosen:
        return []

    open_intervals = []
    for h in chosen:
        start, end = _minutes(h.open_time), _minutes(h.close_time)
        if end > start:
            open_intervals.append((start, end))
    merged_open = _merge_intervals(open_intervals)

    available_units: list[tuple[datetime, datetime]] = []
    for start_min, end_min in merged_open:
        # 只保留完整落在开放区间内的 30 分钟网格单元，避免跨越开放边界。
        grid_start = ((start_min + _SLOT_MINUTES - 1) // _SLOT_MINUTES) * _SLOT_MINUTES
        grid_end = (end_min // _SLOT_MINUTES) * _SLOT_MINUTES
        for minute in range(grid_start, grid_end, _SLOT_MINUTES):
            slot_start = day_start + timedelta(minutes=minute)
            slot_end = slot_start + timedelta(minutes=_SLOT_MINUTES)
            # 72 小时窗口含两端；同时剔除当天已过去的时段。
            if slot_start < now or slot_start > latest:
                continue
            # 半开区间重叠：与维护窗口或活跃预约相交即剔除。
            if any(slot_start < m_end and slot_end > m_start for m_start, m_end in maintenances):
                continue
            if any(slot_start < b_end and slot_end > b_start for b_start, b_end in bookings):
                continue
            available_units.append((slot_start, slot_end))

    # 把连续的 30 分钟单元合并为连续可预约区间。
    slots: list[tuple[datetime, datetime]] = []
    for slot_start, slot_end in available_units:
        if slots and slot_start == slots[-1][1]:
            slots[-1] = (slots[-1][0], slot_end)
        else:
            slots.append((slot_start, slot_end))
    return slots


def query_available_venues(
    db: Session,
    *,
    target: date,
    now: datetime,
    capacity_min: int | None,
    equipment: list[str],
    page: int,
    page_size: int,
) -> AvailableData:
    """查询并返回分页后的空档结果；全程只读。"""
    day_start = datetime(target.year, target.month, target.day)
    day_end = day_start + timedelta(days=1)
    latest = now + timedelta(hours=72)
    weekday = target.weekday()
    window = WindowInfo(now=now.isoformat(), latest_bookable_at=latest.isoformat())

    def empty() -> AvailableData:
        return AvailableData(
            date=target.isoformat(), window=window, items=[], total=0,
            page=page, page_size=page_size,
        )

    # 场地筛选：仅 ENABLED；阶段七叠加 publication_status=PUBLISHED，
    # 历史测试场地（DRAFT/LEGACY）不进入学生空档查询。
    # capacity_min 仅匹配非空 capacity（NULL 视为未配置，不返回）。
    q = (
        db.query(Venue)
        .filter(
            Venue.status == VENUE_STATUS_ENABLED,
            Venue.publication_status == PUBLICATION_PUBLISHED,
        )
        .options(joinedload(Venue.college))
    )
    if capacity_min is not None:
        q = q.filter(Venue.capacity >= capacity_min)
    venues = q.order_by(Venue.id).all()
    if not venues:
        return empty()
    venue_ids = [v.id for v in venues]

    # D-4：equipment 仅筛「启用中的特殊设备审批条件」，绝不代表场地已配备设备。
    if equipment:
        wanted = set(equipment)
        rule_rows = (
            db.query(VenueSpecialRule)
            .filter(
                VenueSpecialRule.venue_id.in_(venue_ids),
                VenueSpecialRule.rule_type == RULE_TYPE_SPECIAL_EQUIPMENT,
                VenueSpecialRule.is_enabled.is_(True),
            )
            .all()
        )
        matched: set[int] = set()
        for rule in rule_rows:
            config = rule.config
            if not isinstance(config, dict):
                continue  # 坏配置保守跳过，不把异常配置当成命中
            types = config.get("equipment_types")
            if not isinstance(types, list):
                continue
            if wanted.intersection(t for t in types if isinstance(t, str)):
                matched.add(rule.venue_id)
        venues = [v for v in venues if v.id in matched]
        venue_ids = [v.id for v in venues]
        if not venue_ids:
            return empty()

    # 批量读取阶段三资产，避免逐场地 N+1。
    hours_map: dict[int, list[VenueHours]] = defaultdict(list)
    for row in db.query(VenueHours).filter(VenueHours.venue_id.in_(venue_ids)).all():
        hours_map[row.venue_id].append(row)

    maintenance_map: dict[int, list[tuple[datetime, datetime]]] = defaultdict(list)
    for row in (
        db.query(VenueMaintenance)
        .filter(
            VenueMaintenance.venue_id.in_(venue_ids),
            VenueMaintenance.start_at < day_end,
            VenueMaintenance.end_at > day_start,
        )
        .all()
    ):
        maintenance_map[row.venue_id].append((row.start_at, row.end_at))

    booking_map: dict[int, list[tuple[datetime, datetime]]] = defaultdict(list)
    lower_bound = day_start - timedelta(minutes=_MAX_BOOKING_MINUTES)
    for row in (
        db.query(Booking)
        .filter(
            Booking.venue_id.in_(venue_ids),
            Booking.start_at >= lower_bound,
            Booking.start_at < day_end,
            Booking.end_at > day_start,
            Booking.status.in_(ACTIVE_BOOKING_STATUSES),
        )
        .all()
    ):
        booking_map[row.venue_id].append((row.start_at, row.end_at))

    hint_map: dict[int, list[str]] = defaultdict(list)
    for row in (
        db.query(VenueSpecialRule)
        .filter(VenueSpecialRule.venue_id.in_(venue_ids), VenueSpecialRule.is_enabled.is_(True))
        .all()
    ):
        hint_map[row.venue_id].append(row.rule_type)

    items: list[AvailableVenueItem] = []
    for venue in venues:
        slots = _slots_for_venue(
            day_start=day_start,
            now=now,
            latest=latest,
            weekday=weekday,
            hours=hours_map[venue.id],
            maintenances=maintenance_map[venue.id],
            bookings=booking_map[venue.id],
        )
        if not slots:
            continue
        rule_types = sorted(set(hint_map[venue.id]))
        items.append(
            AvailableVenueItem(
                venue_id=venue.id,
                name=venue.name,
                display_name=(venue.display_name or venue.name),
                location=venue.location,
                capacity=venue.capacity,
                college_id=venue.college_id,
                college_name=venue.college.name if venue.college else None,
                slots=[
                    SlotItem(start_at=s.isoformat(), end_at=e.isoformat()) for s, e in slots
                ],
                available_minutes=int(
                    sum((e - s).total_seconds() / 60 for s, e in slots)
                ),
                rule_hint=RuleHint(
                    rule_types=rule_types,
                    requires_approval_possible=bool(rule_types),
                ),
            )
        )

    total = len(items)
    offset = (page - 1) * page_size
    return AvailableData(
        date=target.isoformat(),
        window=window,
        items=items[offset : offset + page_size],
        total=total,
        page=page,
        page_size=page_size,
    )
