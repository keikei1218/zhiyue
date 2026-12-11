"""阶段七课程演示场地 Seed（可重复执行、幂等、仅演示用途）。

用途：在已迁移的本地 MySQL（zhiyue）中写入「演示场地」数据，供学生端
场地浏览 / 分类 / 详情 / 空档 / 预约主流程联调使用。

与历史测试数据（S42_* / DEV 等）完全隔离：
- 场地 name 前缀 ``DEMO``，source=DEMO，publication_status=PUBLISHED；
- 预约 booking_no 前缀 ``DEMO``；
- 只更新本 seed 拥有的 DEMO 记录，绝不触碰历史测试场地、历史预约、审计日志。

数据内容（满足课程演示最低要求）：
- 3 个可读演示场地（自习空间 / 小组研讨室 / 活动空间，各带中文名、分类、位置、容量、设备）；
- 每个场地 1~2 条开放时间规则（合计 >=5 条）；
- 10 条 DEMO 历史预约（合理状态分布）。

演示场地使用明确「演示」标识（display_name 含「演示」），不冒充学校真实资源。

执行方式（在 backend 目录下）：
    .venv/Scripts/python.exe scripts/seed_phase7_demo.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session  # noqa: E402

from app.core.database import get_session_factory  # noqa: E402
from app.core.venue_catalog import (  # noqa: E402
    CATEGORY_ACTIVITY,
    CATEGORY_GROUP,
    CATEGORY_STUDY,
    EQUIPMENT_AIR_CONDITIONER,
    EQUIPMENT_PROJECTOR,
    EQUIPMENT_WIFI,
    EQUIPMENT_WHITEBOARD,
    PUBLICATION_PUBLISHED,
    SOURCE_DEMO,
)
from app.models.booking import Booking  # noqa: E402
from app.models.college import College  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.venue import Venue, VenueHours  # noqa: E402

# DEMO 唯一标识前缀，避免与历史测试数据混淆。
_DEMO_VENUE_PREFIX = "DEMO"
_DEMO_BOOKING_PREFIX = "DEMO"

# 3 个演示场地定义。
_DEMO_VENUES = [
    {
        "name": "DEMO-STUDY-101",
        "display_name": "演示·静音自习室 101",
        "category": CATEGORY_STUDY,
        "building": "演示教学楼",
        "floor": "1F",
        "room_label": "101",
        "location": "演示教学楼一层东侧",
        "capacity": 30,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "供个人安静自习使用，配备无线网络与空调，请保持安静。",
        "hours": [
            (None, "07:00", "12:00"),
            (None, "13:00", "23:00"),
        ],
    },
    {
        "name": "DEMO-GROUP-201",
        "display_name": "演示·小组研讨室 201",
        "category": CATEGORY_GROUP,
        "building": "演示教学楼",
        "floor": "2F",
        "room_label": "201",
        "location": "演示教学楼二层南侧",
        "capacity": 8,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI],
        "description": "适合小组讨论与协作，配备白板与投影仪。",
        "hours": [(None, "08:00", "22:00")],
    },
    {
        "name": "DEMO-ACTIVITY-301",
        "display_name": "演示·多功能活动室 301",
        "category": CATEGORY_ACTIVITY,
        "building": "演示活动中心",
        "floor": "3F",
        "room_label": "301",
        "location": "演示活动中心三层大厅旁",
        "capacity": 60,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "适合社团活动、讲座与集体活动，空间开阔。",
        "hours": [
            (None, "08:00", "12:00"),
            (None, "13:30", "21:30"),
        ],
    },
]

# 10 条历史预约（合理状态分布，落在过去时间）。
_DEMO_BOOKINGS = [
    ("DEMO0001", 1, "COMPLETED", 20),
    ("DEMO0002", 1, "COMPLETED", 19),
    ("DEMO0003", 1, "NO_SHOW", 15),
    ("DEMO0004", 1, "CANCELLED", 12),
    ("DEMO0005", 2, "COMPLETED", 10),
    ("DEMO0006", 2, "COMPLETED", 8),
    ("DEMO0007", 2, "CANCELLED", 6),
    ("DEMO0008", 3, "COMPLETED", 4),
    ("DEMO0009", 3, "COMPLETED", 3),
    ("DEMO0010", 3, "NO_SHOW", 2),
]


def _get_or_create_college(session: Session) -> College:
    college = session.query(College).filter(College.code == "DEMOCOLLEGE").first()
    if college is not None:
        return college
    college = College(name="演示学院", code="DEMOCOLLEGE")
    session.add(college)
    session.flush()
    return college


def _get_or_create_student(session: Session, college: College) -> User:
    from app.core.security import hash_password
    from app.models.credit import CreditAccount
    from app.models.user_role import UserRole

    user = session.query(User).filter(User.student_no == "DEMO2024001").first()
    if user is None:
        user = User(
            student_no="DEMO2024001",
            name="演示学生",
            phone="13900000001",
            college_id=college.id,
            password_hash=hash_password("demo123456"),
            is_active=True,
        )
        session.add(user)
        session.flush()
        session.add(UserRole(user_id=user.id, role="STUDENT"))
        session.add(CreditAccount(user_id=user.id, score=100, suspended_until=None))
        session.flush()
    return user


def _sync_venue(session: Session, spec: dict, college: College) -> Venue:
    """按 name 唯一标识查找或创建演示场地；只更新本 seed 拥有的记录。"""
    venue = session.query(Venue).filter(Venue.name == spec["name"]).first()
    if venue is None:
        venue = Venue(
            name=spec["name"],
            display_name=spec["display_name"],
            category=spec["category"],
            building=spec["building"],
            floor=spec["floor"],
            room_label=spec["room_label"],
            location=spec["location"],
            status="ENABLED",
            publication_status=PUBLICATION_PUBLISHED,
            source=SOURCE_DEMO,
            equipment=spec["equipment"],
            image_url=None,
            college_id=college.id,
            capacity=spec["capacity"],
            description=spec["description"],
        )
        session.add(venue)
        session.flush()
    else:
        # 只更新本 seed 拥有的演示场地，不回写历史测试数据。
        if venue.source != SOURCE_DEMO:
            raise RuntimeError(f"场地 {spec['name']} 非本 seed 拥有，拒绝覆盖")
        venue.display_name = spec["display_name"]
        venue.category = spec["category"]
        venue.building = spec["building"]
        venue.floor = spec["floor"]
        venue.room_label = spec["room_label"]
        venue.location = spec["location"]
        venue.publication_status = PUBLICATION_PUBLISHED
        venue.source = SOURCE_DEMO
        venue.equipment = spec["equipment"]
        venue.college_id = college.id
        venue.capacity = spec["capacity"]
        venue.description = spec["description"]

    # 开放时间：先清空本场地的旧时段，再写入（幂等）。
    session.query(VenueHours).filter(VenueHours.venue_id == venue.id).delete(
        synchronize_session=False
    )
    session.flush()
    for weekday, open_t, close_t in spec["hours"]:
        session.add(
            VenueHours(
                venue_id=venue.id,
                weekday=weekday,
                open_time=datetime.strptime(open_t, "%H:%M").time(),
                close_time=datetime.strptime(close_t, "%H:%M").time(),
            )
        )
    session.flush()
    return venue


def main() -> int:
    session: Session = get_session_factory()()
    try:
        college = _get_or_create_college(session)
        student = _get_or_create_student(session, college)

        venue_map: dict[int, Venue] = {}
        for spec in _DEMO_VENUES:
            venue = _sync_venue(session, spec, college)
            venue_map[spec["name"]] = venue

        # 历史预约：按 booking_no 唯一标识，已存在则跳过（不覆盖）。
        now = datetime.now()
        for no, venue_key, status, days_ago in _DEMO_BOOKINGS:
            existing = session.query(Booking).filter(Booking.booking_no == no).first()
            if existing is not None:
                continue
            venue = venue_map[_DEMO_VENUES[venue_key - 1]["name"]]
            start = now - timedelta(days=days_ago, hours=1)
            start = start.replace(minute=0, second=0, microsecond=0)
            end = start + timedelta(minutes=60)
            session.add(
                Booking(
                    booking_no=no,
                    venue_id=venue.id,
                    user_id=student.id,
                    start_at=start,
                    end_at=end,
                    status=status,
                )
            )
        session.flush()

        session.commit()

        venues = (
            session.query(Venue)
            .filter(Venue.source == SOURCE_DEMO)
            .order_by(Venue.id)
            .all()
        )
        hours_count = (
            session.query(VenueHours)
            .filter(VenueHours.venue_id.in_([v.id for v in venues]))
            .count()
        )
        bookings = (
            session.query(Booking)
            .filter(Booking.booking_no.like(f"{_DEMO_BOOKING_PREFIX}%"))
            .count()
        )
        print("PHASE7_DEMO_SEED_OK")
        for v in venues:
            print(f"  场地 id={v.id} name={v.name} display={v.display_name} category={v.category} pub={v.publication_status}")
        print(f"  开放时间条数: {hours_count}")
        print(f"  演示预约条数: {bookings}")
        print(f"  演示学院 id={college.id} 演示学生 id={student.id}")
        return 0
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        print(f"Seed 失败: {type(exc).__name__}: {exc}")
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
