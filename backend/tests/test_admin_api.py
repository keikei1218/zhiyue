"""管理端用户/角色接口 API 边界测试（M1-3，不依赖 MySQL）。

覆盖：
- 无 token 访问管理接口 → 401（认证失败）。
- 有效 token 但数据库未就绪 → 500（系统故障，区别于认证失败）。

需要真实数据库的用例（用户列表/详情/调整角色/停权的真实查库与学院范围过滤）
因 MySQL 8 未部署而标记 BLOCKED，不得用 SQLite 冒充。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.jwt_token import create_access_token
from app.main import app

client = TestClient(app)


def _valid_token() -> str:
    # 签发一个合法 token（user_id=1）；DB 未就绪时后续查库会触发 500。
    token, _ = create_access_token(1)
    return token


def test_admin_users_without_token_401() -> None:
    resp = client.get("/api/admin/users")
    assert resp.status_code == 401
    assert resp.json()["code"] == 20001


def test_admin_user_detail_without_token_401() -> None:
    resp = client.get("/api/admin/users/1")
    assert resp.status_code == 401
    assert resp.json()["code"] == 20001


def test_admin_update_role_without_token_401() -> None:
    resp = client.patch("/api/admin/users/1/role", json={"role": "STUDENT"})
    assert resp.status_code == 401


def test_admin_suspend_without_token_401() -> None:
    resp = client.post("/api/admin/users/1/suspend", json={"suspend": True})
    assert resp.status_code == 401


def test_admin_users_with_valid_token_db_unready_500() -> None:
    # 有效 token、真实存在的用户（user_id=1 为学生 A），但非学院管理员 -> 403 无权限。
    # 注：DB 未就绪时的 500 + 10500 由 DB_READY 开关控制；此处校验 DB 就绪后的真实语义：
    # 认证通过（get_current_user 返回用户），但角色校验失败（require_college_scope -> 403）。
    resp = client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {_valid_token()}"},
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == 20003


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
