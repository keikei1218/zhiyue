"""角色与数据范围（M1-3）。

职责：
- 角色常量（与契约 / 模型 STRING 枚举一致）。
- 从 User.roles 关系读取真实角色集合（不信任 token，token 也不含角色）。
- 场地管理员授权场地集合、学院管理员学院范围、学生本人范围。

设计原则（M1-1 V1.2 已确认）：
- 主角色仅用于兼容与展示，不参与授权。
- 授权一律基于数据库中的真实角色集合（user_roles）。
- 数据范围与角色授权分离，单独校验。
"""
from __future__ import annotations

from app.models.user import User

# 角色枚举（与 API_CONTRACT_V1.md 2.1 节、models/user_role.py 一致）。
ROLE_STUDENT = "STUDENT"
ROLE_VENUE_ADMIN = "VENUE_ADMIN"
ROLE_COLLEGE_ADMIN = "COLLEGE_ADMIN"

# 主角色优先级：学院管理员 > 场地管理员 > 学生（仅用于展示/兼容，不用于授权）。
_PRIMARY_ROLE_ORDER = (ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN, ROLE_STUDENT)


def get_user_roles(user: User) -> set[str]:
    """返回用户真实角色集合（从数据库关系读取）。"""
    return {ur.role for ur in user.roles}


def has_role(user: User, *allowed: str) -> bool:
    """判断用户是否持有 allowed 中任一角色。"""
    return bool(get_user_roles(user) & set(allowed))


def primary_role(user: User) -> str:
    """返回用于展示/兼容的主角色；缺省回退 STUDENT。

    注意：此值不参与任何后端授权判断。
    """
    roles = get_user_roles(user)
    for candidate in _PRIMARY_ROLE_ORDER:
        if candidate in roles:
            return candidate
    return ROLE_STUDENT


def venue_admin_scope(user: User) -> set[int]:
    """场地管理员被授权的场地 ID 集合。

    仅统计 role == VENUE_ADMIN 且 venue_id 非空的关系；
    其他角色的 venue_id 忽略。
    """
    return {
        ur.venue_id
        for ur in user.roles
        if ur.role == ROLE_VENUE_ADMIN and ur.venue_id is not None
    }


def college_admin_scope(user: User) -> int | None:
    """学院管理员所属学院 ID（来自 users.college_id）。

    若用户不持有 COLLEGE_ADMIN 角色，返回 None。
    """
    if not has_role(user, ROLE_COLLEGE_ADMIN):
        return None
    return user.college_id


def is_student(user: User) -> bool:
    """是否为纯学生（持有 STUDENT 且不持有任何管理员角色）。"""
    roles = get_user_roles(user)
    return ROLE_STUDENT in roles and not (roles & {ROLE_VENUE_ADMIN, ROLE_COLLEGE_ADMIN})
