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
    CATEGORY_CLASSROOM,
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

# 10 个演示场地定义（覆盖自习/研讨/活动/普通教室四类，容量与设备组合多样）。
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
        "name": "DEMO-STUDY-102",
        "display_name": "演示·自习阅读室 102",
        "category": CATEGORY_STUDY,
        "building": "演示教学楼",
        "floor": "1F",
        "room_label": "102",
        "location": "演示教学楼一层西侧",
        "capacity": 40,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER, EQUIPMENT_WHITEBOARD],
        "description": "安静阅读与自主学习空间，光线充足，配备白板。",
        "hours": [(None, "07:00", "23:00")],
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
        "name": "DEMO-GROUP-202",
        "display_name": "演示·研讨室 202（四人）",
        "category": CATEGORY_GROUP,
        "building": "演示教学楼",
        "floor": "2F",
        "room_label": "202",
        "location": "演示教学楼二层北侧",
        "capacity": 4,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_WIFI],
        "description": "小型讨论间，适合 2-4 人小组协作。",
        "hours": [(None, "08:00", "22:00")],
    },
    {
        "name": "DEMO-GROUP-203",
        "display_name": "演示·研讨室 203（十二人）",
        "category": CATEGORY_GROUP,
        "building": "演示教学楼",
        "floor": "2F",
        "room_label": "203",
        "location": "演示教学楼二层东侧",
        "capacity": 12,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "中型研讨室，适合 8-12 人团队讨论与汇报。",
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
    {
        "name": "DEMO-ACTIVITY-302",
        "display_name": "演示·活动大厅 302",
        "category": CATEGORY_ACTIVITY,
        "building": "演示活动中心",
        "floor": "3F",
        "room_label": "302",
        "location": "演示活动中心三层主厅",
        "capacity": 100,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "大型活动大厅，适合讲座、晚会与年级集会。",
        "hours": [(None, "08:00", "21:30")],
    },
    {
        "name": "DEMO-CLASS-401",
        "display_name": "演示·普通教室 401",
        "category": CATEGORY_CLASSROOM,
        "building": "演示教学楼",
        "floor": "4F",
        "room_label": "401",
        "location": "演示教学楼四层南侧",
        "capacity": 45,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WHITEBOARD, EQUIPMENT_AIR_CONDITIONER],
        "description": "标准授课教室，配备投影与白板，适合课程与讲座。",
        "hours": [(None, "08:00", "21:00")],
    },
    {
        "name": "DEMO-CLASS-402",
        "display_name": "演示·普通教室 402",
        "category": CATEGORY_CLASSROOM,
        "building": "演示教学楼",
        "floor": "4F",
        "room_label": "402",
        "location": "演示教学楼四层北侧",
        "capacity": 50,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WHITEBOARD, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "标准授课教室，配备投影、白板与无线网络。",
        "hours": [(None, "08:00", "21:00")],
    },
    {
        "name": "DEMO-STUDY-103",
        "display_name": "演示·开放自习区 103",
        "category": CATEGORY_STUDY,
        "building": "演示教学楼",
        "floor": "1F",
        "room_label": "103",
        "location": "演示教学楼一层中庭",
        "capacity": 20,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "开放式自习区域，适合个人学习与轻量交流。",
        "hours": [(None, "07:00", "23:00")],
    },
]

# 14 条历史预约（合理状态分布，落在过去时间，覆盖多种场地）。
_DEMO_BOOKINGS = [
    ("DEMO0001", 1, "COMPLETED", 20),
    ("DEMO0002", 1, "COMPLETED", 19),
    ("DEMO0003", 1, "NO_SHOW", 15),
    ("DEMO0004", 1, "CANCELLED", 12),
    ("DEMO0005", 3, "COMPLETED", 10),
    ("DEMO0006", 3, "COMPLETED", 8),
    ("DEMO0007", 3, "CANCELLED", 6),
    ("DEMO0008", 6, "COMPLETED", 4),
    ("DEMO0009", 6, "COMPLETED", 3),
    ("DEMO0010", 6, "NO_SHOW", 2),
    ("DEMO0011", 2, "COMPLETED", 9),
    ("DEMO0012", 4, "COMPLETED", 7),
    ("DEMO0013", 7, "COMPLETED", 5),
    ("DEMO0014", 8, "CANCELLED", 1),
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


def _get_or_create_admin(
    session: Session,
    college: College,
    student_no: str,
    name: str,
    password: str,
) -> User:
    """创建/复用演示管理员用户（幂等，可追溯，不建角色）。

    按 student_no 唯一标识查找，已存在则复用，不重复创建用户、不覆盖密码、
    不破坏已有预约关联。角色由调用方单独幂等补建。仅操作本 seed 拥有的 DEMO 管理员账号。
    """
    from app.core.security import hash_password

    user = session.query(User).filter(User.student_no == student_no).first()
    if user is None:
        user = User(
            student_no=student_no,
            name=name,
            phone=None,
            college_id=college.id,
            password_hash=hash_password(password),
            is_active=True,
        )
        session.add(user)
        session.flush()
    return user


def _ensure_role(
    session: Session, user: User, role: str, venue_id: int | None
) -> None:
    """幂等补建角色；VENUE_ADMIN 需匹配 venue_id，其余角色 venue_id=None。"""
    from app.models.user_role import UserRole

    existing = (
        session.query(UserRole)
        .filter(UserRole.user_id == user.id, UserRole.role == role)
        .all()
    )
    for ur in existing:
        if (ur.venue_id is None and venue_id is None) or ur.venue_id == venue_id:
            return
    session.add(UserRole(user_id=user.id, role=role, venue_id=venue_id))
    session.flush()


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
    # 环境保护（fail-closed）：必须在任何数据库写入之前执行。
    # production 或未显式声明环境时直接拒绝，防止测试数据写入正式库。
    from scripts.seed_guard import require_seed_env

    require_seed_env()

    session: Session = get_session_factory()()
    try:
        college = _get_or_create_college(session)
        student = _get_or_create_student(session, college)

        # 演示学院管理员 + 场地管理员（修复学院错配：补齐演示学院的管理角色）。
        # 此前演示学院（DEMOCOLLEGE）只有场地与学生，无管理员，导致 DEV 管理员
        # （college=1）无法管理演示场地（college=120），7-C 管理后台写操作全部 403。
        # 这里增补专属演示管理员，归属演示学院，不触碰 DEV 账号与历史数据。
        from app.core import scopes as _scopes

        demo_college_admin = _get_or_create_admin(
            session, college, "DEMOADMINA", "演示学院管理员A", "demo123456",
        )
        demo_venue_admin = _get_or_create_admin(
            session, college, "DEMOVENUEA", "演示场地管理员A", "demo123456",
        )
        # 学院管理员角色：venue_id=None（全院范围）。
        _ensure_role(session, demo_college_admin, _scopes.ROLE_COLLEGE_ADMIN, None)

        venue_map: dict[int, Venue] = {}
        for spec in _DEMO_VENUES:
            venue = _sync_venue(session, spec, college)
            venue_map[spec["name"]] = venue

        # 演示场地管理员：授权演示学院全部演示场地（幂等补建 venue 授权）。
        for _vid in [v.id for v in venue_map.values()]:
            _ensure_role(
                session, demo_venue_admin, _scopes.ROLE_VENUE_ADMIN, _vid
            )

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
        print(f"  演示学院管理员 id={demo_college_admin.id} student_no={demo_college_admin.student_no}")
        print(f"  演示场地管理员 id={demo_venue_admin.id} student_no={demo_venue_admin.student_no} 授权场地数={len(venue_map)}")
        print("  演示管理员登录密码: demo123456（明文见 backend/.seed_credentials.txt，勿提交）")
        return 0
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        print(f"Seed 失败: {type(exc).__name__}: {exc}")
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
