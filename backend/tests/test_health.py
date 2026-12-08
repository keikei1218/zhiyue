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


def test_health_ok() -> None:
    """健康检查返回 200；数据库状态字段按 DB_READY 反映真实可用性。"""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "ok"
    # 数据库是否可用由 check_database_connection 按 DB_READY 决定：
    # DB_READY=true 且可连接 -> available=True；否则 available=False。
    assert "database" in body["data"]
    assert "available" in body["data"]["database"]
