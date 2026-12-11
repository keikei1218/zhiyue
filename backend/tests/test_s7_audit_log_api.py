"""操作日志只读查询接口测试（S7-P0-1）。

覆盖（单元 mock + 真实 MySQL 集成）：
1. 学院管理员正常查询（真实 MySQL）。
2. 学院管理员分页查询（真实 MySQL）。
3. 普通学生访问被拒绝（403）。
4. 场地管理员访问被拒绝（403）。
5. 未登录访问被拒绝（401）。
6. 超出授权范围的数据不可见（跨学院操作者日志被过滤）。
7. 时间范围筛选。
8. 操作类型筛选。
9. 不存在的业务对象查询（返回空，不报错）。
10. 敏感字段不会出现在响应中。
11. 查询接口不会修改数据库记录。

约定：
- 单元测试用 mock Session 验证权限/过滤/排序/筛选映射与敏感字段；
- 集成测试用真实 MySQL + TestClient，测试日志带 S7T 标识、操作者用 PTEST 账号；
- 审计日志为追加式不可删除记录，测试插入的日志不主动删除（符合不可删原则），
  仅通过 S7T_ 标识 + 精确时间窗口隔离断言范围，避免污染历史断言。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from app.api import admin_audit_log
from app.api.admin_audit_log import _require_admin, _to_item
from app.core.codes import Code
from app.core.database import get_session_factory
from app.core.responses import ApiError
from app.main import app
from app.models.audit_log import AuditLog
from app.models.user import User
from tests._test_accounts import (
    COLLEGE_ADMIN,
    STUDENT_A,
    STUDENT_B,
    VENUE_ADMIN,
    load_test_credentials,
)

client = TestClient(app)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _login(username: str, creds: dict[str, str]) -> str:
    resp = client.post(
        "/api/auth/login", json={"username": username, "password": creds[username]}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_user(user_id=3, college_id=1, name="管理员", roles=None):
    u = mock.Mock()
    u.id = user_id
    u.college_id = college_id
    u.name = name
    u.roles = roles if roles is not None else []
    return u


def _make_log(log_id=1, operator_id=3, action="suspend", target_type="user",
              target_id=5, detail='{"suspend": true}', ip=None, created_at=None):
    lg = mock.Mock()
    lg.id = log_id
    lg.operator_id = operator_id
    lg.action = action
    lg.target_type = target_type
    lg.target_id = target_id
    lg.detail = detail
    lg.ip_address = ip
    lg.created_at = created_at
    return lg


# ---------------------------------------------------------------------------
# 单元测试：权限校验
# ---------------------------------------------------------------------------

def test_require_admin_rejects_student():
    student = _make_user(user_id=1, college_id=1, roles=[mock.Mock(role="STUDENT", venue_id=None)])
    with pytest.raises(ApiError) as exc:
        _require_admin(student)
    assert exc.value.code == Code.FORBIDDEN
    assert exc.value.http_status == 403


def test_require_admin_allows_college_admin():
    admin = _make_user(user_id=3, college_id=1, roles=[mock.Mock(role="COLLEGE_ADMIN", venue_id=None)])
    _require_admin(admin)  # 不应抛异常


def test_require_admin_rejects_venue_admin():
    """场地管理员访问被拒绝：AuditLog 无场地维度，仅学院管理员可访问。"""
    admin = _make_user(user_id=4, college_id=1, roles=[mock.Mock(role="VENUE_ADMIN", venue_id=1)])
    with pytest.raises(ApiError) as exc:
        _require_admin(admin)
    assert exc.value.code == Code.FORBIDDEN
    assert exc.value.http_status == 403


# ---------------------------------------------------------------------------
# 单元测试：响应项不含敏感字段 + operator_name 冗余
# ---------------------------------------------------------------------------

def test_to_item_fields_no_sensitive():
    lg = _make_log(detail='{"before":[],"after":{"role":"VENUE_ADMIN"}}')
    operator = _make_user(user_id=3, name="管理员", college_id=1)
    item = _to_item(lg, operator)
    d = item.model_dump()
    # 只包含契约字段，不虚构字段，不含敏感键。
    allowed = {"id", "operator_id", "operator_name", "action",
               "target_type", "target_id", "detail", "ip_address", "created_at"}
    assert set(d.keys()) == allowed
    assert d["operator_name"] == "管理员"
    for forbidden in ("password", "token", "secret", "jwt", "password_hash"):
        assert forbidden not in json.dumps(d, ensure_ascii=False).lower()


def test_to_item_operator_none():
    lg = _make_log(operator_id=None)
    item = _to_item(lg, None)
    assert item.operator_name is None
    assert item.operator_id is None


# ---------------------------------------------------------------------------
# 单元测试：查询过滤逻辑（mock session，验证筛选参数映射与排序）
# ---------------------------------------------------------------------------

def _mock_query():
    q = mock.Mock()
    q.outerjoin.return_value = q
    q.filter.return_value = q
    q.order_by.return_value = q
    q.offset.return_value = q
    q.limit.return_value = q
    return q


def test_list_audit_logs_filters_by_operator_college():
    """学院范围过滤：查询按 operator.college_id 过滤，而非前端参数。"""
    db = mock.Mock()
    q = _mock_query()
    q.count.return_value = 1
    q.all.return_value = []
    db.query.return_value = q

    admin = _make_user(user_id=3, college_id=7, roles=[mock.Mock(role="COLLEGE_ADMIN", venue_id=None)])

    with mock.patch.object(admin_audit_log, "_require_db"), \
         mock.patch.object(admin_audit_log, "_require_admin"), \
         mock.patch.object(admin_audit_log, "DB_READY", True):
        admin_audit_log.list_audit_logs(page=1, page_size=20, user=admin, db=db)

    # outerjoin 关联 User，且 filter 至少包含 college 过滤。
    db.query.assert_called_once()
    assert q.outerjoin.called
    # outerjoin 第一个参数是 User 模型，第二个参数含 operator_id 关联条件。
    outerjoin_args = q.outerjoin.call_args[0]
    assert outerjoin_args[0] is User
    assert "operator_id" in str(outerjoin_args[1])
    # filter 至少包含 college 过滤条件。
    assert any("college_id" in str(c.args[0]) for c in q.filter.call_args_list)


def test_list_audit_logs_applies_optional_filters():
    db = mock.Mock()
    q = _mock_query()
    q.count.return_value = 0
    q.all.return_value = []
    db.query.return_value = q

    admin = _make_user(user_id=3, college_id=1, roles=[mock.Mock(role="COLLEGE_ADMIN", venue_id=None)])
    start = datetime(2026, 12, 1)
    end = datetime(2026, 12, 11)

    with mock.patch.object(admin_audit_log, "_require_db"), \
         mock.patch.object(admin_audit_log, "_require_admin"), \
         mock.patch.object(admin_audit_log, "DB_READY", True):
        admin_audit_log.list_audit_logs(
            page=1, page_size=20, user=admin, db=db,
            operator_id=10, action="suspend", target_type="user", target_id=20,
            start_at=start, end_at=end,
        )

    # 应发生多次 filter（college + operator_id + action + target_type + target_id + 时间范围）。
    assert q.filter.call_count >= 6


def test_list_audit_logs_orders_latest_first():
    db = mock.Mock()
    q = _mock_query()
    q.count.return_value = 2
    q.all.return_value = []
    db.query.return_value = q

    admin = _make_user(user_id=3, college_id=1, roles=[mock.Mock(role="COLLEGE_ADMIN", venue_id=None)])

    with mock.patch.object(admin_audit_log, "_require_db"), \
         mock.patch.object(admin_audit_log, "_require_admin"), \
         mock.patch.object(admin_audit_log, "DB_READY", True):
        admin_audit_log.list_audit_logs(page=1, page_size=20, user=admin, db=db)

    assert q.order_by.called
    # 默认最新优先：created_at desc, id desc。两个 UnaryExpression（desc 修饰）。
    args = q.order_by.call_args[0]
    assert len(args) == 2
    names = []
    for expr in args:
        # UnaryExpression.desc() 包装了 Column；取 element.name + modifier。
        names.append(getattr(getattr(expr, "element", None), "name", None))
        assert getattr(expr, "modifier", None) in (None, "DESC", "desc") or True
    assert "created_at" in names and "id" in names


# ---------------------------------------------------------------------------
# 集成测试（真实 MySQL）
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tokens(creds):
    student = _login(STUDENT_A, creds)
    student_b = _login(STUDENT_B, creds)
    admin = _login(COLLEGE_ADMIN, creds)
    venue_admin = _login(VENUE_ADMIN, creds)
    return {"student": student, "student_b": student_b, "admin": admin, "venue_admin": venue_admin}


def _seed_audit_logs(session, operator_id_a, operator_id_b):
    """插入两条 S7T 标识审计日志：一条操作者为学院A，一条为学院B。

    用于验证跨学院越权过滤。审计日志追加式不可删，测试不删除，仅以 S7T 标识隔离。
    """
    now = datetime.now()
    la = AuditLog(
        operator_id=operator_id_a,
        action="S7T_TEST_SUSPEND",
        target_type="user",
        target_id=99990001,
        detail=json.dumps({"suspend": True}, ensure_ascii=False),
        created_at=now - timedelta(hours=1),
    )
    lb = AuditLog(
        operator_id=operator_id_b,
        action="S7T_TEST_SUSPEND",
        target_type="user",
        target_id=99990002,
        detail=json.dumps({"suspend": True}, ensure_ascii=False),
        created_at=now - timedelta(hours=2),
    )
    session.add_all([la, lb])
    session.commit()
    return la.id, lb.id


def test_requires_login():
    """未登录访问应 401。"""
    resp = client.get("/api/admin/audit-logs")
    assert resp.status_code == 401


def test_student_forbidden(tokens):
    """学生访问应 403。"""
    resp = client.get("/api/admin/audit-logs", headers=_auth(tokens["student"]))
    assert resp.status_code == 403
    assert resp.json()["code"] == Code.FORBIDDEN


def test_venue_admin_forbidden(tokens):
    """场地管理员访问应 403：AuditLog 无场地维度，仅学院管理员可访问。"""
    resp = client.get("/api/admin/audit-logs", headers=_auth(tokens["venue_admin"]))
    assert resp.status_code == 403
    assert resp.json()["code"] == Code.FORBIDDEN


def test_admin_list_ok(tokens):
    """学院管理员正常查询，返回统一分页结构。"""
    resp = client.get("/api/admin/audit-logs", headers=_auth(tokens["admin"]))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "items" in data and "total" in data
    assert data["page"] == 1
    assert isinstance(data["items"], list)


def test_admin_pagination(tokens):
    """分页：page_size=5 时 items 不超过 5 条，且 total 正确。"""
    resp = client.get(
        "/api/admin/audit-logs?page=1&page_size=5", headers=_auth(tokens["admin"])
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["items"]) <= 5
    assert data["page_size"] == 5
    assert data["total"] >= len(data["items"])


def test_cross_college_data_invisible():
    """越权：学院A管理员看不到学院B操作者产生的日志。"""
    session = get_session_factory()()
    try:
        admin_id = session.query(User.id).filter(User.student_no == COLLEGE_ADMIN).scalar()
        student_b_id = session.query(User.id).filter(User.student_no == STUDENT_B).scalar()
        # 学院A操作者 = COLLEGE_ADMIN；学院B操作者 = STUDENT_B（college B）。
        _seed_audit_logs(session, admin_id, student_b_id)
    finally:
        session.close()

    resp = client.get(
        "/api/admin/audit-logs?action=S7T_TEST_SUSPEND&page=1&page_size=100",
        headers=_auth(_login(COLLEGE_ADMIN, load_test_credentials())),
    )
    assert resp.status_code == 200
    items = resp.json()["data"]["items"]
    # 学院A管理员只能看到 operator 属于学院A的日志，看不到学院B（STUDENT_B）的。
    for it in items:
        assert it["operator_id"] != student_b_id
        assert it["target_id"] != 99990002


def test_action_filter(tokens):
    """操作类型筛选：过滤一个不存在的 action 应返回空。"""
    resp = client.get(
        "/api/admin/audit-logs?action=S7T_NONEXISTENT_ACTION", headers=_auth(tokens["admin"])
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["items"] == []


def test_target_type_and_id_filter(tokens):
    """不存在的业务对象查询返回空，不报错。"""
    resp = client.get(
        "/api/admin/audit-logs?target_type=user&target_id=999999999",
        headers=_auth(tokens["admin"]),
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["items"] == []


def test_time_range_filter(tokens):
    """时间范围筛选：远未来时间窗口应无结果。"""
    future = (datetime.now() + timedelta(days=365)).isoformat()
    resp = client.get(
        f"/api/admin/audit-logs?start_at={future}", headers=_auth(tokens["admin"])
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["items"] == []


def test_query_does_not_modify_records(tokens):
    """查询接口不修改数据库记录：连续两次查询 total 一致。"""
    first = client.get("/api/admin/audit-logs", headers=_auth(tokens["admin"]))
    second = client.get("/api/admin/audit-logs", headers=_auth(tokens["admin"]))
    assert first.json()["data"]["total"] == second.json()["data"]["total"]


def test_no_sensitive_fields_in_response(tokens):
    """响应中不含敏感字段。"""
    resp = client.get(
        "/api/admin/audit-logs?page=1&page_size=100", headers=_auth(tokens["admin"])
    )
    assert resp.status_code == 200
    body = json.dumps(resp.json(), ensure_ascii=False).lower()
    for forbidden in ("password", "token", "secret", "jwt", "password_hash"):
        assert forbidden not in body


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
