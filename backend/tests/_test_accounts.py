"""独立测试账号定义（S5-1 收尾：修复早期 pytest 账号 fixture）。

设计约束
--------
- 仅供 pytest 真实 MySQL 集成测试使用，与项目负责人日常登录账号完全隔离。
- 密码在每个 pytest 会话内由 ``secrets`` 安全随机数动态生成，且只存在于进程内存：
  不写入任何文件、不进入 Git、不写入 README / 验收文档、不打印到日志。
- 不修改真实 DEV 用户（DEVADMINA / DEVVENUEA）及任何真实学号账号的密码或状态。
- 账号按 student_no 幂等「创建或初始化」，复用既有 seed 学院/场地数据
  （college 1 / college 2 / venue 1），使 M1-2、M1-3、S3-2~S3-6 的业务断言保持不变。
- 不使用 SQLite，继续使用真实 MySQL（由 app.core.database 提供会话）。
"""
from __future__ import annotations

import secrets

from sqlalchemy.orm import Session

from app.core import scopes
from app.core.security import hash_password
from app.models.credit import CreditAccount
from app.models.user import User
from app.models.user_role import UserRole

# ---------------------------------------------------------------------------
# 专用测试账号标识：PTEST 前缀，与真实 DEV 账号 / 真实学号明确区分
# ---------------------------------------------------------------------------
STUDENT_A = "PTEST_STU_A"
STUDENT_B = "PTEST_STU_B"
COLLEGE_ADMIN = "PTEST_CA_A"
VENUE_ADMIN = "PTEST_VA_A"

# 显示名沿用 seed 约定，保持既有断言（如 /users/me 的 name）语义不变。
STUDENT_A_NAME = "DEV学生A"

# 复用既有 seed 数据：学院A=1、学院B=2、场地A=1。
COLLEGE_A_ID = 1
COLLEGE_B_ID = 2
VENUE_A_ID = 1

# 会话内动态密码：模块加载时生成一次，仅驻留内存，绝不落盘。
_SESSION_PASSWORD = secrets.token_urlsafe(18)


class TestCredentials(dict):
    """兼容历史测试中各种凭据键的只读映射。

    旧测试混用了两类键：``creds["student_a"]``（角色名）与
    ``creds[username]``（学号/工号）。这里统一返回同一份会话内动态密码，
    从而无需改动任何旧测试的登录 helper，也不依赖任何凭据文件。

    ``__repr__`` 做脱敏，避免误打印到 pytest 输出或日志。
    """

    def __missing__(self, key: str) -> str:
        return _SESSION_PASSWORD

    def __repr__(self) -> str:
        return "<TestCredentials [redacted]>"


def load_test_credentials() -> dict[str, str]:
    """返回会话内凭据对象（不读取任何文件、不含任何持久化内容）。"""
    return TestCredentials()


def ensure_test_accounts(session: Session) -> dict[str, int]:
    """幂等创建/初始化 4 个专用测试账号，返回 ``student_no -> user.id``。

    每次会话都会把账号重置为干净初始态（密码、启用状态、角色、信用分），
    以消除测试之间的数据污染；操作范围严格限定在 PTEST_* 账号内。
    """
    spec = [
        (STUDENT_A, STUDENT_A_NAME, COLLEGE_A_ID, "13890000001", scopes.ROLE_STUDENT, None),
        (STUDENT_B, "DEV学生B", COLLEGE_B_ID, "13890000002", scopes.ROLE_STUDENT, None),
        (COLLEGE_ADMIN, "DEV学院管理员A", COLLEGE_A_ID, "13890000003", scopes.ROLE_COLLEGE_ADMIN, None),
        (VENUE_ADMIN, "DEV场地管理员A", COLLEGE_A_ID, "13890000004", scopes.ROLE_VENUE_ADMIN, VENUE_A_ID),
    ]

    password_hash = hash_password(_SESSION_PASSWORD)
    result: dict[str, int] = {}

    for student_no, name, college_id, phone, role, venue_id in spec:
        user = session.query(User).filter(User.student_no == student_no).first()
        if user is None:
            user = User(student_no=student_no, name=name, college_id=college_id)
            session.add(user)
            session.flush()

        # 手机号唯一约束：若被其它账号占用则留空（列表脱敏断言对空值安全跳过）。
        phone_taken = (
            session.query(User)
            .filter(User.phone == phone, User.student_no != student_no)
            .first()
            is not None
        )
        user.phone = None if phone_taken else phone
        user.name = name
        user.college_id = college_id
        user.password_hash = password_hash
        user.is_active = True

        # 角色先清后建，保证每次会话都是确定的单一角色。
        session.query(UserRole).filter(UserRole.user_id == user.id).delete(
            synchronize_session=False
        )
        session.add(UserRole(user_id=user.id, role=role, venue_id=venue_id))

        # 信用账户：保持 100 分、未停权，满足 /users/me 断言。
        account = (
            session.query(CreditAccount)
            .filter(CreditAccount.user_id == user.id)
            .first()
        )
        if account is None:
            session.add(CreditAccount(user_id=user.id, score=100, suspended_until=None))
        else:
            account.score = 100
            account.suspended_until = None

        session.flush()
        result[student_no] = user.id

    session.commit()
    return result
