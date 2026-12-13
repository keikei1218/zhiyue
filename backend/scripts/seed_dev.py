"""开发测试数据 Seed（可重复执行、幂等、仅 DEV）。

用途：在已迁移的本地开发数据库（zhiyue）中写入测试数据，供 M1-2 / M1-3 真实集成测试使用。

安全约束：
- 所有测试用户使用虚构资料，不使用真实学生个人信息。
- 密码使用 security.hash_password() 生成 bcrypt 哈希，不写明文到数据库。
- 密码明文仅写入 Git 忽略的本地文件 .seed_credentials.txt（供本地测试脚本读取），
  不打印到终端、不进入 Git。
- 可重复执行：按唯一标识（学院 code / 学生学号 / 手机号）查找，已存在则跳过，不重复插入。
- 不覆盖、不删除任何现有数据。

执行方式（在 backend 目录下）：
    .venv/Scripts/python.exe scripts/seed_dev.py
"""
from __future__ import annotations

import secrets
import sys
from pathlib import Path

from sqlalchemy.orm import Session

# 允许脚本在 backend 目录下直接运行。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_session_factory  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.college import College  # noqa: E402
from app.models.credit import CreditAccount  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.user_role import UserRole  # noqa: E402
from app.models.venue import Venue  # noqa: E402
from app.core import scopes  # noqa: E402

# DEV 标识前缀，避免与真实数据混淆。
_DEV_PREFIX = "DEV"

# 测试账号密码：每次 seed 随机生成（若已存在凭据文件则复用，保证幂等下的稳定登录）。
_CRED_FILE = Path(__file__).resolve().parents[1] / ".seed_credentials.txt"


def _load_or_create_password(tag: str) -> str:
    """读取或生成某测试账号的明文密码，持久化到 Git 忽略文件（不打印）。"""
    creds: dict[str, str] = {}
    if _CRED_FILE.exists():
        for line in _CRED_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                creds[k.strip()] = v.strip()
    if tag in creds and creds[tag]:
        return creds[tag]
    # 随机密码（16 字节 hex，32 字符，满足 >=8 且 <=72 字节）。
    creds[tag] = secrets.token_hex(16)
    _CRED_FILE.write_text(
        "\n".join(f"{k}={v}" for k, v in sorted(creds.items())) + "\n",
        encoding="utf-8",
    )
    return creds[tag]


def _get_or_create_college(session: Session, name: str, code: str) -> College:
    college = session.query(College).filter(College.code == code).first()
    if college is not None:
        return college
    college = College(name=name, code=code)
    session.add(college)
    session.flush()
    return college


def _get_or_create_user(
    session: Session,
    student_no: str,
    name: str,
    college: College,
    password_tag: str,
    phone: str,
) -> User:
    user = session.query(User).filter(User.student_no == student_no).first()
    if user is None:
        user = session.query(User).filter(User.phone == phone).first()
    if user is not None:
        return user
    user = User(
        student_no=student_no,
        name=name,
        phone=phone,
        college_id=college.id,
        password_hash=hash_password(_load_or_create_password(password_tag)),
        is_active=True,
    )
    session.add(user)
    session.flush()
    return user


def _ensure_role(session: Session, user: User, role: str, venue_id: int | None = None) -> None:
    existing = (
        session.query(UserRole)
        .filter(UserRole.user_id == user.id, UserRole.role == role)
        .all()
    )
    # 场地管理员需匹配 venue_id；其他角色 venue_id 为 None。
    for ur in existing:
        if (ur.venue_id is None and venue_id is None) or ur.venue_id == venue_id:
            return
    session.add(UserRole(user_id=user.id, role=role, venue_id=venue_id))
    session.flush()


def _ensure_credit(session: Session, user: User) -> None:
    acct = session.query(CreditAccount).filter(CreditAccount.user_id == user.id).first()
    if acct is None:
        session.add(CreditAccount(user_id=user.id, score=100, suspended_until=None))
        session.flush()


def _get_or_create_venue(
    session: Session, name: str, college: College, location: str
) -> Venue:
    venue = session.query(Venue).filter(Venue.name == name).first()
    if venue is not None:
        return venue
    venue = Venue(name=name, location=location, status="ENABLED", college_id=college.id)
    session.add(venue)
    session.flush()
    return venue


def main() -> int:
    # 环境保护（fail-closed）：必须在任何数据库写入之前执行。
    # production 或未显式声明环境时直接拒绝，防止测试数据写入正式库。
    from scripts.seed_guard import require_seed_env

    require_seed_env()

    session: Session = get_session_factory()()
    try:
        # 学院 A / B
        college_a = _get_or_create_college(session, f"{_DEV_PREFIX}学院A", f"{_DEV_PREFIX}COLLEGE_A")
        college_b = _get_or_create_college(session, f"{_DEV_PREFIX}学院B", f"{_DEV_PREFIX}COLLEGE_B")

        # 场地 A / B
        venue_a = _get_or_create_venue(session, f"{_DEV_PREFIX}场地A", college_a, "测试楼A栋101")
        venue_b = _get_or_create_venue(session, f"{_DEV_PREFIX}场地B", college_b, "测试楼B栋201")

        # 学生 A（学院 A）、学生 B（学院 B）
        student_a = _get_or_create_user(
            session, f"{_DEV_PREFIX}2024001", f"{_DEV_PREFIX}学生A", college_a, "student_a", "13800000001"
        )
        student_b = _get_or_create_user(
            session, f"{_DEV_PREFIX}2024002", f"{_DEV_PREFIX}学生B", college_b, "student_b", "13800000002"
        )

        # 学院管理员 A（学院 A）
        college_admin_a = _get_or_create_user(
            session, f"{_DEV_PREFIX}ADMINA", f"{_DEV_PREFIX}学院管理员A", college_a, "college_admin_a", "13800000003"
        )

        # 场地管理员 A（学院 A，仅授权场地 A）
        venue_admin_a = _get_or_create_user(
            session, f"{_DEV_PREFIX}VENUEA", f"{_DEV_PREFIX}场地管理员A", college_a, "venue_admin_a", "13800000004"
        )

        # 角色关联
        _ensure_role(session, student_a, scopes.ROLE_STUDENT)
        _ensure_role(session, student_b, scopes.ROLE_STUDENT)
        _ensure_role(session, college_admin_a, scopes.ROLE_COLLEGE_ADMIN)
        _ensure_role(session, venue_admin_a, scopes.ROLE_VENUE_ADMIN, venue_id=venue_a.id)

        # 信用账户
        for u in (student_a, student_b, college_admin_a, venue_admin_a):
            _ensure_credit(session, u)

        session.commit()

        print("Seed 完成。测试账号：")
        print(f"  学生A       student_no={student_a.student_no}  college={college_a.code}")
        print(f"  学生B       student_no={student_b.student_no}  college={college_b.code}")
        print(f"  学院管理员A student_no={college_admin_a.student_no}  college={college_a.code}")
        print(f"  场地管理员A student_no={venue_admin_a.student_no}  venue={venue_a.id}({venue_a.name})")
        print(f"  学院: {college_a.id}/{college_b.id}  场地: {venue_a.id}/{venue_b.id}")
        print("密码明文见 backend/.seed_credentials.txt（已 Git 忽略，勿提交）。")
        return 0
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        print(f"Seed 失败: {type(exc).__name__}: {exc}")
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
