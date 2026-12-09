"""S3-5 特殊预约条件管理真实 MySQL 集成测试。

前置条件：DB_READY=true、已迁移到 0003、已 seed。

覆盖（真实数据库）：
- 迁移后 venue_special_rules 表存在。
- 规则正常保存 / 查询。
- 同一场地同一规则类型唯一（数据库约束）。
- 不同场地可独立配置。
- 整体替换正确（旧规则被替换）。
- 空数组清空。
- 事务失败回滚。
- Schema 校验（非法类型/非法活动/非法设备/非法阈值/重复选项）。
- 权限：学院管理员可操作本学院；跨学院拒绝；场地管理员拒绝；学生拒绝。
- AuditLog 真实落库（venue_special_rules_update）。
- 修改失败时审计与业务同事务回滚。

真实 MySQL，不用 SQLite。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.main import app
from app.models.audit_log import AuditLog
from app.models.venue_special_rule import VenueSpecialRule

client = TestClient(app)

_CRED_FILE = Path(__file__).resolve().parents[1] / ".seed_credentials.txt"

# username -> 凭据文件 key 的映射（凭据 key 是角色名，不是 student_no）。
_USERNAME_TO_CRED_KEY = {
    "DEVADMINA": "college_admin_a",
    "DEVVENUEA": "venue_admin_a",
    "DEV2024001": "student_a",
    "DEV2024002": "student_b",
}


def _load_credentials() -> dict[str, str]:
    if not _CRED_FILE.exists():
        pytest.skip("缺少 .seed_credentials.txt")
    creds: dict[str, str] = {}
    for line in _CRED_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            creds[k.strip()] = v.strip()
    return creds


def _db() -> Session:
    return get_session_factory()()


def _login(username: str, creds: dict[str, str]) -> str:
    key = _USERNAME_TO_CRED_KEY[username]
    resp = client.post("/api/auth/login", json={"username": username, "password": creds[key]})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["token"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _clear_rules(venue_id: int) -> None:
    s = _db()
    try:
        s.query(VenueSpecialRule).filter(VenueSpecialRule.venue_id == venue_id).delete()
        s.commit()
    finally:
        s.close()


def _audit_count(action: str) -> int:
    s = _db()
    try:
        return s.query(AuditLog).filter(AuditLog.action == action).count()
    finally:
        s.close()


@pytest.fixture(autouse=True)
def _cleanup():
    """每个测试前后清理场地 1、2 的特殊规则，避免相互污染。"""
    _clear_rules(1)
    _clear_rules(2)
    yield
    _clear_rules(1)
    _clear_rules(2)


# ============================ 数据库测试 ============================


def test_table_exists_and_migration_applied():
    """0003 引入 venue_special_rules；迁移链推进后 head 会继续前移。

    S4-2-1 新增 0004 后，原断言「alembic_version 恰好为 0003」必然失败，
    但 0003 的结构仍然有效。改为校验「已越过 0003」+ 表结构存在，
    既保留原意，也不随每次迁移失效。
    """
    s = _db()
    try:
        rows = s.execute(text("SELECT version_num FROM alembic_version")).fetchall()
        versions = {r[0] for r in rows}
        assert versions, "alembic_version 为空：迁移未执行"
        assert any(v[:4].isdigit() and int(v[:4]) >= 3 for v in versions), versions
        cols = {
            r[0]
            for r in s.execute(
                text(
                    "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'venue_special_rules'"
                )
            ).fetchall()
        }
        assert {"id", "venue_id", "rule_type", "is_enabled", "config"} <= cols
    finally:
        s.close()


def test_save_and_query_rule(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    body = {
        "rules": [
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 30}}
        ]
    }
    r = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["venue_id"] == 1
    assert len(data["rules"]) == 1
    assert data["rules"][0]["rule_type"] == "PARTICIPANTS_THRESHOLD"

    r = client.get("/api/admin/venues/1/special-rules", headers=_auth_header(token))
    assert r.status_code == 200
    assert len(r.json()["data"]["rules"]) == 1


def test_unique_constraint_same_type_duplicate():
    """直接插库验证 (venue_id, rule_type) 唯一约束。"""
    s = _db()
    try:
        s.add(VenueSpecialRule(venue_id=1, rule_type="EXTERNAL_PARTICIPANTS", is_enabled=True, config={}))
        s.commit()
        s.add(VenueSpecialRule(venue_id=1, rule_type="EXTERNAL_PARTICIPANTS", is_enabled=True, config={}))
        with pytest.raises(Exception):
            s.commit()
        s.rollback()
    finally:
        s.close()


def test_different_venues_independent_rules(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    body_a = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    client.put("/api/admin/venues/1/special-rules", json=body_a, headers=_auth_header(token))

    s = _db()
    try:
        # 场地 2（学院 2）没有规则
        s.add(VenueSpecialRule(venue_id=2, rule_type="SPECIAL_EQUIPMENT", is_enabled=True,
                               config={"equipment_types": ["PROFESSIONAL_AUDIO"]}))
        s.commit()
    finally:
        s.close()

    r = client.get("/api/admin/venues/1/special-rules", headers=_auth_header(token))
    types1 = {x["rule_type"] for x in r.json()["data"]["rules"]}
    assert types1 == {"EXTERNAL_PARTICIPANTS"}


def test_full_replace_replaces_old_rules(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    # 先写两条
    first = {
        "rules": [
            {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}},
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 30}},
        ]
    }
    client.put("/api/admin/venues/1/special-rules", json=first, headers=_auth_header(token))

    # 整体替换为一条不同的
    second = {
        "rules": [
            {"rule_type": "ACTIVITY_TYPE", "is_enabled": True,
             "config": {"activity_types": ["COMPETITION"]}}
        ]
    }
    r = client.put("/api/admin/venues/1/special-rules", json=second, headers=_auth_header(token))
    assert r.status_code == 200
    types = {x["rule_type"] for x in r.json()["data"]["rules"]}
    assert types == {"ACTIVITY_TYPE"}


def test_empty_array_clears_rules(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    first = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    client.put("/api/admin/venues/1/special-rules", json=first, headers=_auth_header(token))

    r = client.put("/api/admin/venues/1/special-rules", json={"rules": []}, headers=_auth_header(token))
    assert r.status_code == 200
    assert r.json()["data"]["rules"] == []

    s = _db()
    try:
        n = s.query(VenueSpecialRule).filter(VenueSpecialRule.venue_id == 1).count()
        assert n == 0
    finally:
        s.close()


def test_transaction_rollback_on_failure(creds=None):
    """重复 rule_type 触发校验失败，验证整体回滚（旧规则保留）。"""
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    before = _audit_count("venue_special_rules_update")

    # 先写一条合法规则
    client.put("/api/admin/venues/1/special-rules",
               json={"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]},
               headers=_auth_header(token))

    # 提交含重复 rule_type 的非法请求（422 校验失败，不改库）
    bad = {
        "rules": [
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 30}},
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 50}},
        ]
    }
    r = client.put("/api/admin/venues/1/special-rules", json=bad, headers=_auth_header(token))
    assert r.status_code == 422

    # 旧规则仍保留（事务未提交）
    r = client.get("/api/admin/venues/1/special-rules", headers=_auth_header(token))
    types = {x["rule_type"] for x in r.json()["data"]["rules"]}
    assert types == {"EXTERNAL_PARTICIPANTS"}
    # 审计没有新增（422 阶段未落审计）
    assert _audit_count("venue_special_rules_update") == before + 1  # 仅第一次合法 PUT 新增 1 条


# ============================ Schema 校验测试 ============================


def test_all_four_rule_types_valid(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    body = {
        "rules": [
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 30}},
            {"rule_type": "ACTIVITY_TYPE", "is_enabled": True,
             "config": {"activity_types": ["ACADEMIC_LECTURE", "COMPETITION"]}},
            {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}},
            {"rule_type": "SPECIAL_EQUIPMENT", "is_enabled": True,
             "config": {"equipment_types": ["PROFESSIONAL_AUDIO", "EXTRA_EQUIPMENT"]}},
        ]
    }
    r = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 200, r.text
    assert len(r.json()["data"]["rules"]) == 4


@pytest.mark.parametrize("rule,label", [
    ({"rule_type": "BAD_TYPE", "is_enabled": True, "config": {}}, "非法规则类型"),
    ({"rule_type": "ACTIVITY_TYPE", "is_enabled": True, "config": {"activity_types": ["BAD"]}}, "非法活动类型"),
    ({"rule_type": "SPECIAL_EQUIPMENT", "is_enabled": True, "config": {"equipment_types": ["BAD"]}}, "非法设备类型"),
    ({"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 0}}, "阈值0"),
    ({"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": -1}}, "阈值负数"),
    ({"rule_type": "ACTIVITY_TYPE", "is_enabled": True, "config": {"activity_types": ["COMPETITION", "COMPETITION"]}}, "活动类型重复"),
    ({"rule_type": "SPECIAL_EQUIPMENT", "is_enabled": True, "config": {"equipment_types": ["PROFESSIONAL_AUDIO", "PROFESSIONAL_AUDIO"]}}, "设备重复"),
    ({"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {"extra": 1}}, "校外人员多字段"),
    ({"rule_type": "ACTIVITY_TYPE", "is_enabled": True, "config": {}}, "活动类型缺配置"),
    ({"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": "30"}}, "阈值字符串"),
])
def test_invalid_schema_rejected(rule, label):
    creds = _load_credentials()
    token = _login("DEVADMINA", creds)
    r = client.put("/api/admin/venues/1/special-rules", json={"rules": [rule]}, headers=_auth_header(token))
    assert r.status_code == 422, f"{label} 应 422，实际 {r.status_code}: {r.text}"


# ============================ API 与权限测试 ============================


def test_college_admin_can_manage_own_college_venue(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    body = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    r = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 200


def test_college_admin_cannot_manage_other_college(creds=None):
    """学院管理员A（学院1）不能操作场地B（学院2）。"""
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    body = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    r = client.put("/api/admin/venues/2/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 403


def test_venue_admin_cannot_modify_rules(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVVENUEA", creds)
    body = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    r = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 403
    r = client.get("/api/admin/venues/1/special-rules", headers=_auth_header(token))
    assert r.status_code == 403


def test_student_cannot_access(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEV2024001", creds)
    r = client.get("/api/admin/venues/1/special-rules", headers=_auth_header(token))
    assert r.status_code == 403
    body = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    r = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 403


def test_audit_log_written(creds=None):
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)
    before = _audit_count("venue_special_rules_update")
    body = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    r = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert r.status_code == 200
    assert _audit_count("venue_special_rules_update") == before + 1


def test_audit_not_written_on_failure(creds=None):
    """越权修改失败时，审计也不应落库。"""
    creds = creds or _load_credentials()
    token = _login("DEVVENUEA", creds)
    before = _audit_count("venue_special_rules_update")
    body = {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}}]}
    client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert _audit_count("venue_special_rules_update") == before


def test_resave_same_rule_types_no_unique_conflict(creds=None):
    """S3-7 回归：同一 rule_type 二次保存必须成功（不触发唯一约束 1062）。

    S3-5 实现中「删除旧规则 + 插入新规则」在同一次 flush 内完成，
    SQLAlchemy UnitOfWork 先 INSERT 后 DELETE，导致同类型规则二次保存
    命中 uq_venue_special_rule_type 而返回 500。修复为删除后先 flush。
    """
    creds = creds or _load_credentials()
    token = _login("DEVADMINA", creds)

    body = {
        "rules": [
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 50}},
            {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": False, "config": {}},
        ]
    }
    first = client.put("/api/admin/venues/1/special-rules", json=body, headers=_auth_header(token))
    assert first.status_code == 200, first.text

    # 第二次保存：规则类型完全相同，仅修改启用状态与阈值（真实页面「再次保存」路径）。
    body2 = {
        "rules": [
            {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 80}},
            {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}},
        ]
    }
    second = client.put("/api/admin/venues/1/special-rules", json=body2, headers=_auth_header(token))
    assert second.status_code == 200, second.text
    got = {x["rule_type"]: x for x in second.json()["data"]["rules"]}
    assert set(got) == {"PARTICIPANTS_THRESHOLD", "EXTERNAL_PARTICIPANTS"}
    assert got["PARTICIPANTS_THRESHOLD"]["config"]["min_participants"] == 80
    assert got["EXTERNAL_PARTICIPANTS"]["is_enabled"] is True

    # 重新读取（页面刷新路径）应与第二次提交一致。
    read_back = client.get("/api/admin/venues/1/special-rules", headers=_auth_header(token))
    assert read_back.status_code == 200
    back = {x["rule_type"]: x for x in read_back.json()["data"]["rules"]}
    assert back["PARTICIPANTS_THRESHOLD"]["config"]["min_participants"] == 80
    assert back["EXTERNAL_PARTICIPANTS"]["is_enabled"] is True

    # 数据行数正确，无重复残留。
    s = _db()
    try:
        n = s.query(VenueSpecialRule).filter(VenueSpecialRule.venue_id == 1).count()
        assert n == 2
    finally:
        s.close()

    # 清理，避免影响其他用例。
    client.put("/api/admin/venues/1/special-rules", json={"rules": []}, headers=_auth_header(token))
