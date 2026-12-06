"""基础工程健康检查测试。

运行方式（安装依赖后）：cd backend && pytest -q
第一阶段不安装依赖，因此此处只提供测试用例，不在当前环境执行。
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_ok() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert "health" in body["data"]


def test_health_ok_without_database() -> None:
    """第一阶段未安装 MySQL，健康检查必须仍返回 200 且报告数据库未启用。"""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "ok"
    assert body["data"]["database"]["available"] is False
    assert body["data"]["database"]["detail"] == "database_not_enabled_in_phase1"
