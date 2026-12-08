"""权限依赖与数据范围校验单元测试（M1-3，不依赖 MySQL）。

覆盖 deps.py 中 require_roles / require_college_admin / require_venue_admin /
require_college_scope / require_venue_in_scope / require_self 的逻辑，
通过直接调用依赖工厂产出的 _checker 函数（传入 mock User）验证 403/放行行为。
"""
from __future__ import annotations

import pytest

from app.api import deps
from app.core import scopes
from app.core.codes import Code
from app.core.responses import ApiError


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


def _venue_admin(uid=2, college_id=1, venue_ids=(10,)):
    return _User(uid, college_id, [_Role(scopes.ROLE_VENUE_ADMIN, v) for v in venue_ids])


def _college_admin(uid=3, college_id=1):
    return _User(uid, college_id, [_Role(scopes.ROLE_COLLEGE_ADMIN)])


# --- require_roles ---

def test_require_roles_allows_matching():
    checker = deps.require_roles(scopes.ROLE_COLLEGE_ADMIN)
    assert checker(_college_admin()).id == 3


def test_require_roles_denies_non_matching():
    checker = deps.require_roles(scopes.ROLE_COLLEGE_ADMIN)
    with pytest.raises(ApiError) as exc:
        checker(_student())
    assert exc.value.http_status == 403
    assert exc.value.code == Code.FORBIDDEN


# --- require_college_admin ---

def test_require_college_admin_allows():
    assert deps.require_college_admin(_college_admin()).id == 3


def test_require_college_admin_denies_student():
    with pytest.raises(ApiError) as exc:
        deps.require_college_admin(_student())
    assert exc.value.http_status == 403


def test_require_college_admin_denies_venue_admin():
    with pytest.raises(ApiError) as exc:
        deps.require_college_admin(_venue_admin())
    assert exc.value.http_status == 403


# --- require_venue_admin ---

def test_require_venue_admin_allows():
    assert deps.require_venue_admin(_venue_admin()).id == 2


def test_require_venue_admin_denies_student():
    with pytest.raises(ApiError) as exc:
        deps.require_venue_admin(_student())
    assert exc.value.http_status == 403


# --- require_college_scope ---

def test_require_college_scope_returns_college_id():
    assert deps.require_college_scope(_college_admin(college_id=7)) == 7


def test_require_college_scope_denies_no_college():
    with pytest.raises(ApiError) as exc:
        deps.require_college_scope(_college_admin(college_id=None))
    assert exc.value.http_status == 403


def test_require_college_scope_denies_student():
    with pytest.raises(ApiError):
        deps.require_college_scope(_student())


# --- require_venue_in_scope ---

def test_require_venue_in_scope_allows_authorized():
    checker = deps.require_venue_in_scope(10)
    assert checker(_venue_admin(venue_ids=(10, 20))).id == 2


def test_require_venue_in_scope_denies_unauthorized_venue():
    checker = deps.require_venue_in_scope(99)
    with pytest.raises(ApiError) as exc:
        checker(_venue_admin(venue_ids=(10, 20)))
    assert exc.value.http_status == 403


def test_require_venue_in_scope_allows_college_admin():
    # 学院管理员拥有全院场地管理权限，不受单场地限制。
    checker = deps.require_venue_in_scope(99)
    assert checker(_college_admin()).id == 3


def test_require_venue_in_scope_denies_student():
    checker = deps.require_venue_in_scope(10)
    with pytest.raises(ApiError):
        checker(_student())


# --- require_self ---

def test_require_self_allows_self():
    checker = deps.require_self(1)
    assert checker(_student(uid=1)).id == 1


def test_require_self_denies_other_student():
    checker = deps.require_self(2)
    with pytest.raises(ApiError) as exc:
        checker(_student(uid=1))
    assert exc.value.http_status == 403


def test_require_self_allows_admin_other_user():
    # 管理员访问他人数据由业务接口另行控制，require_self 对管理员放行。
    checker = deps.require_self(999)
    assert checker(_college_admin()).id == 3


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
