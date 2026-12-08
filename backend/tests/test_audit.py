"""审计日志补充逻辑单元测试（M1-3 收尾，不依赖 MySQL）。

覆盖：
- _write_audit 正确构造 AuditLog（operator/target/action/detail）并加入 session（不单独 commit）。
- 审计 detail 为 JSON 且不含敏感字段（密码/token/secret/jwt）。
- update_role / suspend_user 在业务变更时调用审计写入，且与业务共用同一 commit（事务一致语义）。

真实数据库的「审计记录落库 + 失败回滚」集成验证因 MySQL 8 未就绪而标记 BLOCKED，
不得用 SQLite 冒充 MySQL 8 集成测试。
"""
from __future__ import annotations

import json
from unittest import mock

import pytest

from app.api import admin_users


def _make_db():
    db = mock.Mock()
    db.query.return_value.filter.return_value.delete.return_value = 0
    db.query.return_value.filter.return_value.all.return_value = []
    db.query.return_value.filter.return_value.first.return_value = None
    return db


def _make_user(user_id=3, college_id=1, name="管理员", roles=None):
    u = mock.Mock()
    u.id = user_id
    u.college_id = college_id
    u.name = name
    u.student_no = "ADMIN"
    u.phone = "13800138000"
    u.is_active = True
    u.roles = roles if roles is not None else []
    return u


# --- _write_audit 单元测试（mock AuditLog 类，验证构造入参） ---

def test_write_audit_adds_record_to_session():
    db = _make_db()
    fake_record = mock.Mock()
    with mock.patch.object(admin_users, "AuditLog", return_value=fake_record) as audit_cls:
        admin_users._write_audit(
            db, operator_id=7, action="role_change", target_id=5,
            detail={"before": [], "after": {"role": "VENUE_ADMIN"}},
        )

    # 构造 AuditLog 的入参正确。
    kwargs = audit_cls.call_args.kwargs
    assert kwargs["operator_id"] == 7
    assert kwargs["action"] == "role_change"
    assert kwargs["target_type"] == "user"
    assert kwargs["target_id"] == 5
    assert json.loads(kwargs["detail"])["after"]["role"] == "VENUE_ADMIN"

    # 加入 session，但不单独 commit（与业务同事务）。
    db.add.assert_called_once_with(fake_record)
    db.commit.assert_not_called()


def test_write_audit_detail_is_json_and_no_sensitive_fields():
    db = _make_db()
    with mock.patch.object(admin_users, "AuditLog") as audit_cls:
        admin_users._write_audit(db, 1, "suspend", 2, {"suspend": True})
    detail = audit_cls.call_args.kwargs["detail"]
    # 必须是合法 JSON 字符串。
    assert json.loads(detail) == {"suspend": True}
    for forbidden in ("password", "token", "secret", "jwt"):
        assert forbidden not in detail.lower()


def test_write_audit_action_constants():
    assert admin_users._ACTION_ROLE_CHANGE == "role_change"
    assert admin_users._ACTION_SUSPEND == "suspend"


# --- update_role 审计写入与事务一致 ---

def test_update_role_writes_audit_and_commits_once():
    db = _make_db()
    operator = _make_user(user_id=10, college_id=1)
    target = _make_user(user_id=20, college_id=1, name="学生")
    student_role = mock.Mock(role="STUDENT", venue_id=None)
    target.roles = [student_role]
    # before 读取（db.query(UserRole).filter(...).all()）返回现有角色 STUDENT。
    db.query.return_value.filter.return_value.all.return_value = [student_role]

    body = mock.Mock()
    body.role = "VENUE_ADMIN"
    body.venue_id = 88

    # UserRole 构造会触发 SQLAlchemy relationship 解析，需在无 mapper 环境下 mock 掉。
    with mock.patch.object(admin_users, "_get_scoped_user", return_value=target), \
         mock.patch.object(admin_users, "_require_db"), \
         mock.patch.object(admin_users, "UserRole") as user_role_cls, \
         mock.patch.object(admin_users, "_write_audit") as audit, \
         mock.patch.object(admin_users, "DB_READY", True):
        user_role_cls.return_value.venue_id = 88
        admin_users.update_role(
            user_id=20, body=body, college_id=1,
            current_user=operator, db=db,
        )

    # 业务 + 审计共用同一 commit（仅一次）。
    db.commit.assert_called_once()

    # 审计入参：操作者、目标、action、before/after。
    audit.assert_called_once()
    _, kwargs = audit.call_args
    assert kwargs["operator_id"] == 10
    assert kwargs["target_id"] == 20
    assert kwargs["action"] == "role_change"
    assert kwargs["detail"]["after"]["role"] == "VENUE_ADMIN"
    assert kwargs["detail"]["after"]["venue_id"] == 88
    # before 来自数据库现有角色（STUDENT）。
    assert kwargs["detail"]["before"] == [{"role": "STUDENT", "venue_id": None}]


def test_update_role_invalid_role_no_audit_no_commit():
    db = _make_db()
    operator = _make_user(user_id=10, college_id=1)
    body = mock.Mock()
    body.role = "SUPER_ADMIN"  # 非法角色

    from app.core.responses import ApiError
    with mock.patch.object(admin_users, "_require_db"), \
         mock.patch.object(admin_users, "_write_audit") as audit, \
         mock.patch.object(admin_users, "DB_READY", True):
        with pytest.raises(ApiError):
            admin_users.update_role(
                user_id=20, body=body, college_id=1,
                current_user=operator, db=db,
            )

    audit.assert_not_called()
    db.commit.assert_not_called()


# --- suspend_user 审计写入与事务一致 ---

def test_suspend_user_writes_audit_and_commits_once():
    db = _make_db()
    operator = _make_user(user_id=10, college_id=1)
    target = _make_user(user_id=20, college_id=1, name="学生")

    body = mock.Mock()
    body.suspend = True

    with mock.patch.object(admin_users, "_get_scoped_user", return_value=target), \
         mock.patch.object(admin_users, "_require_db"), \
         mock.patch.object(admin_users, "_write_audit") as audit, \
         mock.patch.object(admin_users, "DB_READY", True):
        admin_users.suspend_user(
            user_id=20, body=body, college_id=1,
            current_user=operator, db=db,
        )

    db.commit.assert_called_once()
    assert target.is_active is False  # suspend=True -> is_active=False

    audit.assert_called_once()
    _, kwargs = audit.call_args
    assert kwargs["operator_id"] == 10
    assert kwargs["target_id"] == 20
    assert kwargs["action"] == "suspend"
    assert kwargs["detail"] == {"suspend": True}


def test_suspend_self_rejected_no_audit_no_commit():
    db = _make_db()
    operator = _make_user(user_id=10, college_id=1)
    body = mock.Mock()
    body.suspend = True

    from app.core.responses import ApiError
    with mock.patch.object(admin_users, "_require_db"), \
         mock.patch.object(admin_users, "_write_audit") as audit, \
         mock.patch.object(admin_users, "DB_READY", True):
        with pytest.raises(ApiError):
            admin_users.suspend_user(
                user_id=10,  # 与 operator 相同，不可停权自己
                body=body, college_id=1,
                current_user=operator, db=db,
            )

    audit.assert_not_called()
    db.commit.assert_not_called()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
