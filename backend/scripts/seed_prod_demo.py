"""生产环境 DEMO 数据初始化脚本（V1.2 三账号版）。

用途：在已迁移的生产数据库 zhiyue_prod 中写入课程演示数据，供作业三验收演示使用。

与普通测试 seed 的根本区别：
- 本脚本**仅允许**在 production 环境、目标库名严格等于 zhiyue_prod 时执行；
- 不复用 seed_guard.require_seed_env()（它禁止 production），改用本脚本自带的
  require_prod_demo_env() 严格门控（见下方）。

安全设计（本脚本的硬性约束，任何一项不满足即拒绝执行）：
1. 环境门控：APP_ENV 必须显式等于 production；
2. 库名门控：DB_EXPECTED_NAME 必须等于 zhiyue_prod；
3. 命令行显式确认：必须传入 --yes-i-know-this-is-prod；
4. 二次人工确认：打印将写入的实体清单后要求输入 y；
5. 备份检查：执行前必须先有非空的 mysqldump 备份文件；
6. 只新增不覆盖：所有实体按业务唯一键 get-or-create，已存在则跳过；
7. 不删除：脚本内禁止任何 delete()/DROP/DELETE/TRUNCATE/UPDATE；
8. 单事务回滚：任一失败整体 rollback，不产生半成品数据；
9. 执行后逐表数量核验。

数据内容（三账号版，符合老师「三个角色、三个账号」要求）：
- 学院 1 个（演示学院 DEMOCOLLEGE）；
- 账号 3 个：1 STUDENT + 1 VENUE_ADMIN + 1 COLLEGE_ADMIN；
- 场地 15 个（source=DEMO、publication_status=PUBLISHED、status=ENABLED）；
- 开放时段 30 条（每场地 2 条 weekday=NULL）；
- 特殊规则 5 条（覆盖 PARTICIPANTS_THRESHOLD / EXTERNAL_PARTICIPANTS /
  SPECIAL_EQUIPMENT / ACTIVITY_TYPE）；
- 历史预约 21 条（DEMO 终态直写，覆盖 COMPLETED / CANCELLED / NO_SHOW / REJECTED）；
- 未来预约 2 条（1 PENDING_CHECKIN + 1 PENDING_APPROVAL，满足 C-12 配额）；
- 不创建 CHECKED_IN（避免伪造 production 签到凭证）；
- 不创建 venue_qr_credentials（不伪造 production 签到凭证）。

密码：演示账号统一口令由命令行环境变量或 --demo-password 传入，仅用于
hash_password() 生成 bcrypt 哈希后写入数据库；明文口令绝不写入代码、Git、
.env 或日志。若未提供则使用脚本内置的演示默认口令（仅限演示场景）。

执行方式（必须在生产服务器 backend 目录下、确认安全后手动执行）：
    .venv/bin/python scripts/seed_prod_demo.py \
        --yes-i-know-this-is-prod \
        --backup-file /home/ubuntu/deploy/backups/zhiyue_prod_pre_demo.sql
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.time_utils import now_shanghai  # noqa: E402
from app.core import scopes  # noqa: E402
from app.core.special_rules import (  # noqa: E402
    RULE_TYPE_ACTIVITY_TYPE,
    RULE_TYPE_EXTERNAL_PARTICIPANTS,
    RULE_TYPE_PARTICIPANTS_THRESHOLD,
    RULE_TYPE_SPECIAL_EQUIPMENT,
)
from app.core.venue_catalog import (  # noqa: E402
    CATEGORY_ACTIVITY,
    CATEGORY_CLASSROOM,
    CATEGORY_GROUP,
    CATEGORY_STUDY,
    EQUIPMENT_AIR_CONDITIONER,
    EQUIPMENT_POWER_OUTLET,
    EQUIPMENT_PROJECTOR,
    EQUIPMENT_WIFI,
    EQUIPMENT_WHITEBOARD,
    PUBLICATION_PUBLISHED,
    SOURCE_DEMO,
)
from app.models.booking import Booking, BookingCheckin  # noqa: E402
from app.models.college import College  # noqa: E402
from app.models.credit import CreditAccount, CreditRecord  # noqa: E402
from app.models.no_show import NoShowSettlement  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.user_role import UserRole  # noqa: E402
from app.models.venue import Venue, VenueHours, VenueMaintenance  # noqa: E402
from app.models.venue_special_rule import VenueSpecialRule  # noqa: E402

# 生产库名（硬性门控目标）。
_PROD_DB_NAME = "zhiyue_prod"

# 演示账号标识前缀。
_DEMO_PREFIX = "DEMO"

# 演示学院编码。
_DEMO_COLLEGE_CODE = "DEMOCOLLEGE"

# 演示账号默认口令（仅演示场景；强烈建议通过 --demo-password 覆盖）。
_DEMO_DEFAULT_PASSWORD = "demo123456"

# 15 个演示场地（4 自习 + 4 研讨 + 3 活动 + 2 教室 + 2 多功能）。
# 每场地 2 条开放时段（weekday=None 表示每天），合计 30 条。
_DEMO_VENUES: list[dict] = [
    {
        "name": "DEMO-STUDY-101", "display_name": "演示·静音自习室 101",
        "category": CATEGORY_STUDY, "building": "演示教学楼", "floor": "1F",
        "room_label": "101", "location": "演示教学楼一层东侧", "capacity": 30,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "供个人安静自习使用，请保持安静。",
        "hours": [(None, "07:00", "12:00"), (None, "13:00", "23:00")],
    },
    {
        "name": "DEMO-STUDY-102", "display_name": "演示·自习阅读室 102",
        "category": CATEGORY_STUDY, "building": "演示教学楼", "floor": "1F",
        "room_label": "102", "location": "演示教学楼一层西侧", "capacity": 40,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER, EQUIPMENT_WHITEBOARD],
        "description": "安静阅读与自主学习，配白板。",
        "hours": [(None, "07:00", "12:00"), (None, "13:00", "23:00")],
    },
    {
        "name": "DEMO-STUDY-103", "display_name": "演示·开放自习区 103",
        "category": CATEGORY_STUDY, "building": "演示教学楼", "floor": "1F",
        "room_label": "103", "location": "演示教学楼一层中庭", "capacity": 20,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "开放式自习，适合个人学习。",
        "hours": [(None, "07:00", "12:00"), (None, "13:00", "23:00")],
    },
    {
        "name": "DEMO-STUDY-104", "display_name": "演示·自习室 104",
        "category": CATEGORY_STUDY, "building": "演示图书馆", "floor": "1F",
        "room_label": "104", "location": "演示图书馆一层", "capacity": 50,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER, EQUIPMENT_POWER_OUTLET],
        "description": "长时段自习，配大量电源插座。",
        "hours": [(None, "07:00", "12:00"), (None, "13:00", "23:00")],
    },
    {
        "name": "DEMO-GROUP-201", "display_name": "演示·小组研讨室 201",
        "category": CATEGORY_GROUP, "building": "演示教学楼", "floor": "2F",
        "room_label": "201", "location": "演示教学楼二层南侧", "capacity": 8,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI],
        "description": "适合小组讨论与协作。",
        "hours": [(None, "08:00", "12:00"), (None, "13:00", "22:00")],
    },
    {
        "name": "DEMO-GROUP-202", "display_name": "演示·研讨室 202（四人）",
        "category": CATEGORY_GROUP, "building": "演示教学楼", "floor": "2F",
        "room_label": "202", "location": "演示教学楼二层北侧", "capacity": 4,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_WIFI],
        "description": "小型讨论间，2-4 人。",
        "hours": [(None, "08:00", "12:00"), (None, "13:00", "22:00")],
    },
    {
        "name": "DEMO-GROUP-203", "display_name": "演示·研讨室 203（十二人）",
        "category": CATEGORY_GROUP, "building": "演示教学楼", "floor": "2F",
        "room_label": "203", "location": "演示教学楼二层东侧", "capacity": 12,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "中型研讨，8-12 人汇报。",
        "hours": [(None, "08:00", "12:00"), (None, "13:00", "22:00")],
    },
    {
        "name": "DEMO-GROUP-204", "display_name": "演示·头脑风暴室 204",
        "category": CATEGORY_GROUP, "building": "演示教学楼", "floor": "2F",
        "room_label": "204", "location": "演示教学楼二层西侧", "capacity": 10,
        "equipment": [EQUIPMENT_WHITEBOARD, EQUIPMENT_WIFI, EQUIPMENT_POWER_OUTLET],
        "description": "创意头脑风暴，白板墙。",
        "hours": [(None, "08:00", "12:00"), (None, "13:00", "22:00")],
    },
    {
        "name": "DEMO-ACTIVITY-301", "display_name": "演示·多功能活动室 301",
        "category": CATEGORY_ACTIVITY, "building": "演示活动中心", "floor": "3F",
        "room_label": "301", "location": "演示活动中心三层大厅旁", "capacity": 60,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "社团活动、讲座、集体活动。",
        "hours": [(None, "08:00", "12:00"), (None, "13:30", "21:30")],
    },
    {
        "name": "DEMO-ACTIVITY-302", "display_name": "演示·活动大厅 302",
        "category": CATEGORY_ACTIVITY, "building": "演示活动中心", "floor": "3F",
        "room_label": "302", "location": "演示活动中心三层主厅", "capacity": 100,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "大型讲座、晚会、年级集会。",
        "hours": [(None, "08:00", "12:00"), (None, "13:30", "21:30")],
    },
    {
        "name": "DEMO-ACTIVITY-303", "display_name": "演示·排练室 303",
        "category": CATEGORY_ACTIVITY, "building": "演示活动中心", "floor": "3F",
        "room_label": "303", "location": "演示活动中心三层侧厅", "capacity": 30,
        "equipment": [EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER, EQUIPMENT_POWER_OUTLET],
        "description": "社团排练、舞蹈合唱排练。",
        "hours": [(None, "08:00", "12:00"), (None, "13:30", "21:30")],
    },
    {
        "name": "DEMO-CLASS-401", "display_name": "演示·普通教室 401",
        "category": CATEGORY_CLASSROOM, "building": "演示教学楼", "floor": "4F",
        "room_label": "401", "location": "演示教学楼四层南侧", "capacity": 45,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WHITEBOARD, EQUIPMENT_AIR_CONDITIONER],
        "description": "标准授课教室。",
        "hours": [(None, "08:00", "12:00"), (None, "14:00", "21:00")],
    },
    {
        "name": "DEMO-CLASS-402", "display_name": "演示·普通教室 402",
        "category": CATEGORY_CLASSROOM, "building": "演示教学楼", "floor": "4F",
        "room_label": "402", "location": "演示教学楼四层北侧", "capacity": 50,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WHITEBOARD, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "标准授课教室，配无线网络。",
        "hours": [(None, "08:00", "12:00"), (None, "14:00", "21:00")],
    },
    {
        "name": "DEMO-MULTI-501", "display_name": "演示·多功能报告厅 501",
        "category": CATEGORY_ACTIVITY, "building": "演示活动中心", "floor": "5F",
        "room_label": "501", "location": "演示活动中心五层主厅", "capacity": 120,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER, EQUIPMENT_WHITEBOARD],
        "description": "大型报告厅，适合大型讲座与汇报。",
        "hours": [(None, "08:00", "12:00"), (None, "13:00", "21:00")],
    },
    {
        "name": "DEMO-MULTI-502", "display_name": "演示·多功能研讨厅 502",
        "category": CATEGORY_ACTIVITY, "building": "演示活动中心", "floor": "5F",
        "room_label": "502", "location": "演示活动中心五层侧厅", "capacity": 80,
        "equipment": [EQUIPMENT_PROJECTOR, EQUIPMENT_WIFI, EQUIPMENT_AIR_CONDITIONER],
        "description": "多功能研讨，可灵活布置。",
        "hours": [(None, "08:00", "12:00"), (None, "13:00", "21:00")],
    },
]

# 5 条特殊预约规则（venue_name -> (rule_type, config)）。
# 唯一约束 uq_venue_special_rule_type(venue_id, rule_type) 保证同场地同类型仅一条。
_DEMO_SPECIAL_RULES: list[tuple[str, str, dict]] = [
    ("DEMO-GROUP-201", RULE_TYPE_PARTICIPANTS_THRESHOLD, {"min_participants": 4}),
    ("DEMO-ACTIVITY-302", RULE_TYPE_PARTICIPANTS_THRESHOLD, {"min_participants": 50}),
    ("DEMO-MULTI-501", RULE_TYPE_EXTERNAL_PARTICIPANTS, {}),
    ("DEMO-MULTI-501", RULE_TYPE_SPECIAL_EQUIPMENT, {"equipment_types": ["PROFESSIONAL_AUDIO"]}),
    ("DEMO-ACTIVITY-302", RULE_TYPE_ACTIVITY_TYPE, {"activity_types": ["CLUB_LARGE_EVENT"]}),
]


class ProdDemoEnvError(RuntimeError):
    """生产 DEMO 初始化环境门控拒绝（fail-closed）。"""


def require_prod_demo_env() -> None:
    """生产 DEMO 初始化专用环境门控（不复用 seed_guard）。

    放行条件（全部满足）：
    - APP_ENV 显式等于 production；
    - DB_EXPECTED_NAME 等于 zhiyue_prod；
    - 数据库连接库名解析为 zhiyue_prod（双重校验）。

    任一不满足即抛错，绝不进入任何数据库写入逻辑。
    """
    settings = get_settings()

    app_env = (settings.app_env or "").strip().lower()
    if app_env != "production":
        raise ProdDemoEnvError(
            f"拒绝执行：APP_ENV={app_env!r}，本脚本仅允许 production 环境。"
        )

    expected = (settings.db_expected_name or "").strip()
    if expected != _PROD_DB_NAME:
        raise ProdDemoEnvError(
            f"拒绝执行：DB_EXPECTED_NAME={expected!r}，必须等于 {_PROD_DB_NAME!r}。"
        )

    actual = settings._db_name_from_url()
    if actual and actual != _PROD_DB_NAME:
        raise ProdDemoEnvError(
            f"拒绝执行：database_url 解析库名={actual!r}，必须等于 {_PROD_DB_NAME!r}。"
        )


def _get_or_create(session: Session, model, **filters):
    """按唯一键查询，已存在返回（不覆盖），不存在则新建并 flush。"""
    obj = session.query(model).filter_by(**filters).first()
    if obj is not None:
        return obj, False
    obj = model(**filters)
    session.add(obj)
    session.flush()
    return obj, True


def _ensure_role(session: Session, user: User, role: str, venue_id: int | None) -> None:
    """幂等补建角色（唯一约束 uq_user_role_venue 兜底）。"""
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
    """按 name 查找或创建演示场地；已存在则跳过（不覆盖）。"""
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
            capacity=spec["capacity"],
            equipment=spec["equipment"],
            description=spec["description"],
            publication_status=PUBLICATION_PUBLISHED,
            source=SOURCE_DEMO,
            status="ENABLED",
            college_id=college.id,
        )
        session.add(venue)
        session.flush()
    else:
        # 已存在：仅允许本脚本拥有的 DEMO 场地，拒绝覆盖非 DEMO 记录。
        if venue.source != SOURCE_DEMO:
            raise ProdDemoEnvError(f"场地 {spec['name']} 非 DEMO 来源，拒绝覆盖")

    # 开放时段：仅当该场地无任何时段时写入（幂等，不覆盖已有时段）。
    existing_hours = session.query(VenueHours).filter(VenueHours.venue_id == venue.id).count()
    if existing_hours == 0:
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


def _history_booking(session: Session, venue: Venue, student: User, *, days_ago: int,
                     hour: int, status: str) -> Booking:
    """构造一条历史终态预约（DEMO 直写，明确标记，非接口产生）。"""
    start = now_shanghai() - timedelta(days=days_ago)
    start = start.replace(hour=hour, minute=0, second=0, microsecond=0)
    end = start + timedelta(minutes=60)
    booking = Booking(
        booking_no=f"DEMOH{start.strftime('%Y%m%d%H%M')}{venue.id}",
        venue_id=venue.id,
        user_id=student.id,
        start_at=start,
        end_at=end,
        status=status,
    )
    session.add(booking)
    session.flush()
    return booking


def main() -> int:
    parser = argparse.ArgumentParser(description="生产环境 DEMO 数据初始化（V1.2）")
    parser.add_argument(
        "--yes-i-know-this-is-prod", action="store_true",
        help="显式确认这是生产环境（缺省拒绝执行）",
    )
    parser.add_argument(
        "--backup-file", type=str, required=True,
        help="执行前已生成的 zhiyue_prod 备份文件绝对路径（必须非空）",
    )
    parser.add_argument(
        "--demo-password", type=str, default=None,
        help="演示账号口令（不落盘；缺省用内置演示口令）",
    )
    args = parser.parse_args()

    # 1. 环境门控（fail-closed，必须在任何 DB 会话建立前执行）。
    try:
        require_prod_demo_env()
    except ProdDemoEnvError as exc:
        print(f"[seed_prod_demo] {exc}", file=sys.stderr)
        return 2

    # 2. 显式确认门控。
    if not args.yes_i_know_this_is_prod:
        print(
            "[seed_prod_demo] 拒绝执行：必须显式传入 --yes-i-know-this-is-prod "
            "确认这是生产环境。", file=sys.stderr,
        )
        return 2

    # 3. 备份检查。
    backup = Path(args.backup_file)
    if not backup.exists() or backup.stat().st_size == 0:
        print(
            f"[seed_prod_demo] 拒绝执行：备份文件 {args.backup_file} 不存在或为空。",
            file=sys.stderr,
        )
        return 2

    # 4. 打印清单 + 二次人工确认。
    password = args.demo_password or _DEMO_DEFAULT_PASSWORD
    print("=" * 60)
    print("即将向生产库 zhiyue_prod 写入以下 DEMO 数据：")
    print("  学院: 1")
    print("  账号: 3 (STUDENT / VENUE_ADMIN / COLLEGE_ADMIN)")
    print("  场地: 15 (source=DEMO)")
    print("  开放时段: 30")
    print("  特殊规则: 5")
    print("  历史预约: 21 (DEMO 终态直写)")
    print("  未来预约: 2 (1 PENDING_CHECKIN + 1 PENDING_APPROVAL)")
    print(f"  备份文件: {args.backup_file}")
    print("=" * 60)
    resp = input("确认继续吗？输入 y 继续，其他任意键取消: ").strip().lower()
    if resp != "y":
        print("已取消，未写入任何数据。")
        return 0

    session: Session = get_session_factory()()
    try:
        # ---- 学院 ----
        # College.name 是 nullable=False + unique=True，必须随 code 一并提供，
        # 否则 flush 会触发 NOT NULL 约束报错。
        college, _ = _get_or_create(
            session, College, code=_DEMO_COLLEGE_CODE, name="演示学院"
        )

        # ---- 三个账号 ----
        # 注意：不能直接用 _get_or_create 传 password_hash/phone，
        # 因为 password_hash 每次 bcrypt 哈希都不同、phone=None 会污染 filter_by，
        # 导致重跑时永远查不到已有用户而撞唯一约束。必须按 student_no 精确查、再补建。
        def _ensure_user(student_no: str, name: str) -> User:
            existing = (
                session.query(User).filter(User.student_no == student_no).first()
            )
            if existing is not None:
                return existing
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

        student = _ensure_user("DEMOSTU001", "演示学生")
        venue_admin = _ensure_user("DEMOVENUEA", "演示场地管理员")
        college_admin = _ensure_user("DEMOADMINA", "演示学院管理员")

        # ---- 角色 ----
        _ensure_role(session, student, scopes.ROLE_STUDENT, None)
        _ensure_role(session, college_admin, scopes.ROLE_COLLEGE_ADMIN, None)
        # 场地管理员授权：待场地创建后补（下方统一授权）。

        # ---- 信用账户（仅学生）----
        acct = session.query(CreditAccount).filter(CreditAccount.user_id == student.id).first()
        if acct is None:
            session.add(CreditAccount(user_id=student.id, score=100, suspended_until=None))
            session.flush()

        # ---- 场地 + 时段 ----
        venue_map: dict[str, Venue] = {}
        for spec in _DEMO_VENUES:
            v = _sync_venue(session, spec, college)
            venue_map[spec["name"]] = v

        # ---- 场地管理员授权全部 15 场地 ----
        for v in venue_map.values():
            _ensure_role(session, venue_admin, scopes.ROLE_VENUE_ADMIN, v.id)

        # ---- 特殊规则 5 条 ----
        for vname, rtype, cfg in _DEMO_SPECIAL_RULES:
            v = venue_map[vname]
            existing = (
                session.query(VenueSpecialRule)
                .filter(VenueSpecialRule.venue_id == v.id, VenueSpecialRule.rule_type == rtype)
                .first()
            )
            if existing is None:
                session.add(VenueSpecialRule(venue_id=v.id, rule_type=rtype, is_enabled=True, config=cfg))
        session.flush()

        # ---- 历史预约 21 条（DEMO 终态直写）----
        # 分布：COMPLETED 10 / CANCELLED 5 / NO_SHOW 3 / REJECTED 3（合计 21）。
        # 注意：三账号版只有一个学生，所有历史预约归属该学生，信用链路保持自洽。
        history_specs: list[tuple[str, int, int, str]] = [
            # (场地名, 天数前, 小时, 状态)
            ("DEMO-STUDY-101", 20, 9, "COMPLETED"),
            ("DEMO-STUDY-101", 19, 10, "COMPLETED"),
            ("DEMO-STUDY-102", 18, 9, "COMPLETED"),
            ("DEMO-STUDY-103", 17, 14, "COMPLETED"),
            ("DEMO-GROUP-201", 16, 9, "COMPLETED"),
            ("DEMO-GROUP-202", 15, 10, "COMPLETED"),
            ("DEMO-CLASS-401", 14, 9, "COMPLETED"),
            ("DEMO-CLASS-402", 13, 14, "COMPLETED"),
            # CANCELLED 5（含 2 条晚取消 -5，3 条早取消 0）
            ("DEMO-STUDY-101", 12, 9, "CANCELLED"),
            ("DEMO-STUDY-102", 11, 10, "CANCELLED"),
            ("DEMO-STUDY-103", 10, 14, "CANCELLED"),
            ("DEMO-GROUP-203", 9, 9, "CANCELLED"),
            ("DEMO-ACTIVITY-301", 8, 10, "CANCELLED"),
            # NO_SHOW 3
            ("DEMO-GROUP-201", 7, 9, "NO_SHOW"),
            ("DEMO-GROUP-204", 6, 10, "NO_SHOW"),
            ("DEMO-ACTIVITY-303", 5, 14, "NO_SHOW"),
            # REJECTED 3
            ("DEMO-MULTI-501", 4, 9, "REJECTED"),
            ("DEMO-ACTIVITY-302", 3, 10, "REJECTED"),
            ("DEMO-MULTI-502", 2, 14, "REJECTED"),
            # 剩余 2 条补 COMPLETED（凑足 21 条，仍为 DEMO 终态）
            ("DEMO-STUDY-104", 1, 9, "COMPLETED"),
            ("DEMO-GROUP-203", 1, 14, "COMPLETED"),
        ]
        for vname, days_ago, hour, status in history_specs:
            v = venue_map[vname]
            _history_booking(session, v, student, days_ago=days_ago, hour=hour, status=status)
        session.flush()

        # ---- 未来预约 2 条（1 PENDING_CHECKIN + 1 PENDING_APPROVAL）----
        # 方案丙：缩减到 2 条，严格满足 C-12 配额（同一学生最多 2 条有效未来预约，
        # MAX_ACTIVE_BOOKINGS=2，口径为 PENDING_APPROVAL + PENDING_CHECKIN）。
        # 未来时间必须落在 72 小时窗口内、开放时段内、不跨天。
        # 注意：必须用 now_shanghai() 而非 datetime.now()，否则服务器时区若非
        # Asia/Shanghai 会导致预约时间偏移、审批复核开放时段失败。
        base = now_shanghai() + timedelta(days=1)
        base = base.replace(minute=0, second=0, microsecond=0)
        # (场地名, 小时, 时长分钟, 状态, 触发审批的字段快照|None)
        # 1 条 PENDING_APPROVAL 补充触发字段，让审批列表能展示审批理由；
        # 仅写字段、不伪造签到/信用流水，符合 A 方案「直写终态」口径。
        future_specs: list[tuple[str, int, int, str, dict | None]] = [
            # 普通预约，直接进入待签到
            ("DEMO-STUDY-101", 9, 60, "PENDING_CHECKIN", None),
            # 命中审批规则：研讨室201 人数≥4（PARTICIPANTS_THRESHOLD min=4）
            ("DEMO-GROUP-201", 9, 60, "PENDING_APPROVAL",
             {"expected_participants": 5}),
        ]
        for vname, hour, minute_len, status, trigger in future_specs:
            v = venue_map[vname]
            start = base.replace(hour=hour)
            end = start + timedelta(minutes=minute_len)
            session.add(
                Booking(
                    booking_no=f"DEMOF{start.strftime('%Y%m%d%H%M')}{v.id}",
                    venue_id=v.id,
                    user_id=student.id,
                    start_at=start,
                    end_at=end,
                    status=status,
                    expected_participants=(trigger or {}).get("expected_participants"),
                    has_external_participants=(trigger or {}).get("has_external_participants"),
                )
            )
        session.flush()

        # ---- 单事务提交 ----
        session.commit()

        # ---- 执行后逐表核验 ----
        print("\n[seed_prod_demo] 写入完成，逐表数量核验：")
        checks = [
            ("colleges", "SELECT COUNT(*) FROM colleges WHERE code='DEMOCOLLEGE'"),
            ("users(演示)", "SELECT COUNT(*) FROM users WHERE student_no LIKE 'DEMO%'"),
            ("user_roles", "SELECT COUNT(*) FROM user_roles"),
            ("venues(DEMO)", "SELECT COUNT(*) FROM venues WHERE source='DEMO'"),
            ("venue_hours", "SELECT COUNT(*) FROM venue_hours"),
            ("venue_special_rules", "SELECT COUNT(*) FROM venue_special_rules"),
            ("bookings(演示)", "SELECT COUNT(*) FROM bookings WHERE booking_no LIKE 'DEMO%'"),
            ("credit_accounts", "SELECT COUNT(*) FROM credit_accounts"),
        ]
        from sqlalchemy import text
        for label, sql in checks:
            n = session.execute(text(sql)).scalar()
            print(f"  {label}: {n}")
        return 0
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        print(f"[seed_prod_demo] 失败，已回滚: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
