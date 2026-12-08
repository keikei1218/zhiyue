"""角色识别与数据范围工具单元测试（M1-3，不依赖 MySQL）。

使用轻量 Mock User 对象（含 roles 关系）验证 scopes 模块的纯函数逻辑。
"""
from __future__ import annotations

import pytest

from app.core import scopes


class _Role:
    def __init__(self, role: str, venue_id: int | None = None):
        self.role = role
        self.venue_id = venue_id


class _User:
    def __init__(self, user_id: int, college_id: int | None, roles: list[_Role]):
        self.id = user_id
        self.college_id = college_id
        self.roles = roles


def _student(uid=1, college_id=1):
    return _User(uid, college_id, [_Role(scopes.ROLE_STUDENT)])


def _venue_admin(uid=2, college_id=1, venue_ids=(10, 20)):
    return _User(uid, college_id, [_Role(scopes.ROLE_VENUE_ADMIN, v) for v in venue_ids])


def _college_admin(uid=3, college_id=1):
    return _User(uid, college_id, [_Role(scopes.ROLE_COLLEGE_ADMIN)])


def test_get_user_roles_student():
    assert scopes.get_user_roles(_student()) == {scopes.ROLE_STUDENT}


def test_get_user_roles_venue_admin():
    u = _venue_admin()
    assert scopes.get_user_roles(u) == {scopes.ROLE_VENUE_ADMIN}


def test_has_role_positive():
    assert scopes.has_role(_student(), scopes.ROLE_STUDENT) is True


def test_has_role_negative():
    assert scopes.has_role(_student(), scopes.ROLE_COLLEGE_ADMIN) is False


def test_primary_role_student():
    assert scopes.primary_role(_student()) == scopes.ROLE_STUDENT


def test_primary_role_priority_college_over_venue():
    # 多角色：学院管理员优先于场地管理员（仅展示用）。
    u = _User(9, 1, [
        _Role(scopes.ROLE_VENUE_ADMIN, 10),
        _Role(scopes.ROLE_COLLEGE_ADMIN),
    ])
    assert scopes.primary_role(u) == scopes.ROLE_COLLEGE_ADMIN


def test_venue_admin_scope_collects_venue_ids():
    u = _venue_admin(venue_ids=(10, 20, 30))
    assert scopes.venue_admin_scope(u) == {10, 20, 30}


def test_venue_admin_scope_ignores_non_venue_roles():
    # STUDENT 角色不应贡献 venue_id。
    u = _User(9, 1, [
        _Role(scopes.ROLE_VENUE_ADMIN, 10),
        _Role(scopes.ROLE_STUDENT, 99),  # 异常数据，应忽略
    ])
    assert scopes.venue_admin_scope(u) == {10}


def test_venue_admin_scope_empty_for_student():
    assert scopes.venue_admin_scope(_student()) == set()


def test_college_admin_scope_returns_college_id():
    assert scopes.college_admin_scope(_college_admin(college_id=5)) == 5


def test_college_admin_scope_none_for_student():
    assert scopes.college_admin_scope(_student()) is None


def test_college_admin_scope_none_for_no_college():
    u = _college_admin(college_id=None)
    assert scopes.college_admin_scope(u) is None


def test_is_student_true():
    assert scopes.is_student(_student()) is True


def test_is_student_false_for_admin():
    assert scopes.is_student(_college_admin()) is False
    assert scopes.is_student(_venue_admin()) is False


def test_is_student_false_for_multi_role():
    # 同时持有 STUDENT + 管理员角色 → 不算纯学生。
    u = _User(9, 1, [_Role(scopes.ROLE_STUDENT), _Role(scopes.ROLE_VENUE_ADMIN, 10)])
    assert scopes.is_student(u) is False


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
