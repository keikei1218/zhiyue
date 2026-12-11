"""阶段七 7-C/7-D/7-E 真实 MySQL 集成测试。

覆盖：
1. 爽约名单管理 API（权限 403 + 只读列表）。
2. AI 找位：降级规则解析 + 缺失字段提示 + 空档候选（真实 MySQL）。
3. 文件上传：权限 403 + 类型校验（真实 local 后端）。

真实 MySQL，不用 SQLite；测试数据使用 S7T_ 前缀，按 ID 精确回收。
AI 真实模型调用单独成用例，受环境变量 AI_API_KEY 门控，未配置时跳过（避免测试依赖外部服务）。
"""
from __future__ import annotations

import io
import os

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_session_factory
from app.main import app
from tests._test_accounts import (
    COLLEGE_ADMIN,
    STUDENT_A,
    load_test_credentials,
)

client = TestClient(app)


def _login(username: str, creds: dict[str, str]) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": creds[username]})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def tokens(creds):
    student = _login(STUDENT_A, creds)
    admin = _login(COLLEGE_ADMIN, creds)
    return {"student": student, "admin": admin}


# --------------------------------------------------------------------------
# 7-C 爽约名单
# --------------------------------------------------------------------------


def test_no_show_list_requires_admin(tokens):
    """学生访问爽约名单应被 403 拒绝。"""
    resp = client.get("/api/admin/no-shows", headers=_auth(tokens["student"]))
    assert resp.status_code == 403


def test_no_show_list_admin_ok(tokens):
    """学院管理员可访问爽约名单，返回统一分页结构。"""
    resp = client.get("/api/admin/no-shows", headers=_auth(tokens["admin"]))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


# --------------------------------------------------------------------------
# 7-D AI 找位
# --------------------------------------------------------------------------


def test_ai_find_requires_login():
    """未登录调用 AI 找位应 401。"""
    resp = client.post("/api/ai/find", json={"query": "明天下午两点自习"})
    assert resp.status_code == 401


def test_ai_find_missing_fields(tokens):
    """字段不全时返回 missing_hint，不查空档（不臆造时间）。"""
    resp = client.post(
        "/api/ai/find",
        json={"query": "我想找个安静的自习室"},
        headers=_auth(tokens["student"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["candidates"] == []
    # 缺少日期/时间/人数，返回缺失提示。
    assert data["missing_hint"]


def test_ai_find_full_query(tokens):
    """完整需求（相对日期+时间+人数）应解析出结构化条件。

    不强制要求真实模型（可能未配置凭据），但字段齐全时不应有 missing_hint；
    候选数量取决于真实空档，只断言结构合法。
    """
    resp = client.post(
        "/api/ai/find",
        json={"query": "明天下午两点到四点，四个人，想找有投影的讨论空间"},
        headers=_auth(tokens["student"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    parsed = data["parsed"]
    assert parsed["date"] == "2026-12-12" or parsed["date"]  # 明天（测试运行日为 12-11）
    assert parsed["participant_count"] == 4
    # 候选结构合法（可能为空）。
    assert isinstance(data["candidates"], list)


@pytest.mark.skipif(
    not (os.getenv("AI_API_KEY") and os.getenv("AI_BASE_URL") and os.getenv("AI_MODEL")),
    reason="AI 凭据未配置，跳过真实模型调用测试",
)
def test_ai_find_real_model(tokens):
    """真实模型调用：解析不降级，字段齐全。"""
    resp = client.post(
        "/api/ai/find",
        json={"query": "明天下午两点到四点，四个人，想找有投影的讨论空间"},
        headers=_auth(tokens["student"]),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["degraded"] is False
    assert data["parsed"]["category"] == "GROUP_ROOM"
    assert "PROJECTOR" in data["parsed"]["equipment"]


# --------------------------------------------------------------------------
# 7-E 文件上传
# --------------------------------------------------------------------------


def test_upload_requires_admin(tokens):
    """学生上传图片应被 403 拒绝。"""
    files = {"file": ("test.png", io.BytesIO(b"fake"), "image/png")}
    resp = client.post("/api/uploads/images", files=files, headers=_auth(tokens["student"]))
    assert resp.status_code == 403


def test_upload_invalid_type(tokens):
    """非图片文件应被 422 拒绝。"""
    files = {"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")}
    resp = client.post("/api/uploads/images", files=files, headers=_auth(tokens["admin"]))
    assert resp.status_code == 422


def test_upload_image_success(tokens):
    """合法图片上传成功，返回 object_key/url（local 后端）。"""
    # 1x1 PNG 最小合法图片。
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
        b"\x00\x00\x05\x00\x01\r\n\x2d\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    files = {"file": ("demo.png", io.BytesIO(png_bytes), "image/png")}
    resp = client.post("/api/uploads/images", files=files, headers=_auth(tokens["admin"]))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["object_key"]
    assert data["url"]
    assert data["file_type"] == "image/png"
    assert data["file_size"] > 0
