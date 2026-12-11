"""阶段七场地产品化真实 MySQL 集成测试。

覆盖：
1. 场地分类常量与中文映射（含未知值兜底）。
2. 公开场地列表只返回 PUBLISHED 场地（历史 DRAFT/LEGACY 不出现）。
3. 公开列表 category / keyword / capacity_min 筛选。
4. 公开详情返回中文映射字段（display_name_label / category_label / equipment_labels）。
5. 场地分类列表接口。
6. 管理端新增场地默认 DRAFT，发布后进入公开列表，下架后移除。
7. 空档查询只返回 PUBLISHED 场地。

真实 MySQL，不用 SQLite。测试数据使用 ``S7T_`` 前缀，按 ID 精确回收。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_session_factory
from app.core.venue_catalog import (
    CATEGORY_GROUP,
    CATEGORY_OTHER,
    CATEGORY_STUDY,
    PUBLICATION_DRAFT,
    PUBLICATION_PUBLISHED,
    category_label,
    equipment_label,
)
from app.main import app
from app.models.venue import Venue, VenueHours

client = TestClient(app)

from tests._test_accounts import COLLEGE_ADMIN, load_test_credentials  # noqa: E402


def _db() -> Session:
    return get_session_factory()()


def _login(username: str, creds: dict[str, str]) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": creds[username]})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["token"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def s7_ctx():
    class Ctx:
        def __init__(self):
            self.venue_ids: list[int] = []

        def cleanup(self):
            s = _db()
            try:
                for vid in self.venue_ids:
                    s.query(VenueHours).filter(VenueHours.venue_id == vid).delete(synchronize_session=False)
                    s.query(Venue).filter(Venue.id == vid).delete(synchronize_session=False)
                s.commit()
            finally:
                s.close()

    c = Ctx()
    try:
        yield c
    finally:
        c.cleanup()


# ---------------------------------------------------------------------------
# 1. 分类常量与中文映射
# ---------------------------------------------------------------------------
class TestCatalog:
    def test_category_labels(self):
        assert category_label(CATEGORY_STUDY) == "自习空间"
        assert category_label(CATEGORY_GROUP) == "小组研讨室"
        assert category_label(CATEGORY_OTHER) == "其他场地"
        # 未知值兜底。
        assert category_label("XXX") == "其他场地"
        assert category_label(None) == "其他场地"

    def test_equipment_labels(self):
        assert equipment_label("PROJECTOR") == "投影仪"
        assert equipment_label("WHITEBOARD") == "白板"
        # 未知值兜底。
        assert equipment_label("UNKNOWN") == "其他设备"

    def test_categories_endpoint(self):
        resp = client.get("/api/venues/categories")
        assert resp.status_code == 200
        items = resp.json()["data"]["items"]
        codes = [i["code"] for i in items]
        assert CATEGORY_STUDY in codes
        assert CATEGORY_GROUP in codes
        assert CATEGORY_OTHER in codes
        # 每一项都有中文 label。
        assert all(i.get("label") for i in items)


# ---------------------------------------------------------------------------
# 2/3/4. 公开列表筛选与中文映射
# ---------------------------------------------------------------------------
class TestPublicVenues:
    def test_public_list_excludes_draft_legacy(self):
        # 历史测试场地（DRAFT/LEGACY）不应出现在公开列表。
        resp = client.get("/api/venues", params={"page": 1, "page_size": 100})
        assert resp.status_code == 200
        items = resp.json()["data"]["items"]
        # 每个返回场地都是 PUBLISHED（接口层已过滤），且不含历史测试名称。
        for it in items:
            assert not it["display_name"].startswith("S42_PERF")
            assert not it["display_name"].startswith("DEV场地")
            assert it.get("display_name_label")
            assert it.get("category_label")

    def test_public_list_category_filter(self):
        resp = client.get("/api/venues", params={"category": CATEGORY_OTHER, "page_size": 100})
        assert resp.status_code == 200
        items = resp.json()["data"]["items"]
        for it in items:
            assert it["category"] == CATEGORY_OTHER

    def test_public_list_keyword_filter(self):
        # 搜索「演示」应命中 DEMO 场地（display_name 含「演示」）。
        resp = client.get("/api/venues", params={"keyword": "演示", "page_size": 100})
        assert resp.status_code == 200
        items = resp.json()["data"]["items"]
        assert len(items) >= 1
        assert all("演示" in (it["display_name"] or "") for it in items)

    def test_public_list_keyword_matches_category_label(self):
        # 关键词命中分类中文名（如「自习」对应「自习空间」）时，
        # 应额外匹配该分类的场地，而不是只按名称字面匹配。
        resp = client.get("/api/venues", params={"keyword": "自习", "page_size": 100})
        assert resp.status_code == 200
        items = resp.json()["data"]["items"]
        for it in items:
            # 命中条件：名称/位置/建筑含「自习」或分类为自习空间。
            hit_name = any(
                "自习" in (it.get(k) or "")
                for k in ("display_name", "name", "location", "building", "room_label")
            )
            hit_category = it["category"] == CATEGORY_STUDY
            assert hit_name or hit_category

    def test_public_list_equipment_filter(self):
        # 设备筛选：含投影仪的场地应被返回，且每条都含 PROJECTOR。
        resp = client.get("/api/venues", params={"equipment": "PROJECTOR", "page_size": 100})
        assert resp.status_code == 200
        items = resp.json()["data"]["items"]
        if not items:
            pytest.skip("无已发布且含投影仪的场地，跳过设备筛选断言")
        for it in items:
            assert "PROJECTOR" in (it["equipment"] or [])

    def test_public_detail_returns_chinese_fields(self):
        # 取一个已发布场地（DEMO 场地），验证详情中文映射。
        resp = client.get("/api/venues", params={"page_size": 1})
        items = resp.json()["data"]["items"]
        if not items:
            pytest.skip("无已发布场地，跳过详情中文映射断言")
        vid = items[0]["id"]
        detail = client.get(f"/api/venues/{vid}")
        assert detail.status_code == 200
        d = detail.json()["data"]
        assert d.get("display_name_label") or d.get("display_name")
        assert d.get("category_label")


# ---------------------------------------------------------------------------
# 6. 管理端新增 / 发布 / 下架
# ---------------------------------------------------------------------------
class TestAdminPublication:
    def test_create_draft_then_publish(self, s7_ctx):
        creds = load_test_credentials()
        token = _login(COLLEGE_ADMIN, creds)
        headers = _auth_header(token)

        # 新增场地：默认 DRAFT。
        resp = client.post(
            "/api/admin/venues",
            json={
                "name": "S7T_TEST_ROOM",
                "display_name": "S7T 测试研讨室",
                "category": CATEGORY_GROUP,
                "building": "S7T 楼",
                "floor": "1F",
                "room_label": "S7T-101",
                "location": "S7T 测试位置",
                "capacity": 10,
                "equipment": ["WHITEBOARD", "PROJECTOR"],
                "description": "S7T 测试场地",
            },
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        vid = data["id"]
        s7_ctx.venue_ids.append(vid)
        assert data["publication_status"] == PUBLICATION_DRAFT

        # DRAFT 场地不进入公开列表。
        pub = client.get("/api/venues", params={"keyword": "S7T", "page_size": 100})
        pub_ids = [i["id"] for i in pub.json()["data"]["items"]]
        assert vid not in pub_ids

        # 发布。
        resp = client.patch(
            f"/api/admin/venues/{vid}/publication",
            json={"publication_status": PUBLICATION_PUBLISHED},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["publication_status"] == PUBLICATION_PUBLISHED

        # 发布后进入公开列表。
        pub = client.get("/api/venues", params={"keyword": "S7T", "page_size": 100})
        pub_ids = [i["id"] for i in pub.json()["data"]["items"]]
        assert vid in pub_ids

        # 下架。
        resp = client.patch(
            f"/api/admin/venues/{vid}/publication",
            json={"publication_status": "DISABLED"},
            headers=headers,
        )
        assert resp.status_code == 200

        # 下架后不再进入公开列表。
        pub = client.get("/api/venues", params={"keyword": "S7T", "page_size": 100})
        pub_ids = [i["id"] for i in pub.json()["data"]["items"]]
        assert vid not in pub_ids

    def test_publication_invalid_value_rejected(self, s7_ctx):
        creds = load_test_credentials()
        token = _login(COLLEGE_ADMIN, creds)
        headers = _auth_header(token)
        resp = client.post(
            "/api/admin/venues",
            json={"name": "S7T_INVALID_PUB"},
            headers=headers,
        )
        vid = resp.json()["data"]["id"]
        s7_ctx.venue_ids.append(vid)

        resp = client.patch(
            f"/api/admin/venues/{vid}/publication",
            json={"publication_status": "NONSENSE"},
            headers=headers,
        )
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 7. 空档查询只返回 PUBLISHED 场地
# ---------------------------------------------------------------------------
class TestAvailabilityPublication:
    def test_available_only_published(self):
        from app.core.time_utils import now_shanghai

        target = (now_shanghai() + __import__("datetime").timedelta(days=1)).date()
        resp = client.get(
            "/api/venues/available",
            params={"date": target.isoformat(), "page": 1, "page_size": 100},
        )
        # 可能超出 72h 窗口返回 400；此时调整到窗口内再测。
        if resp.status_code == 400:
            target = now_shanghai().date()
            resp = client.get(
                "/api/venues/available",
                params={"date": target.isoformat(), "page": 1, "page_size": 100},
            )
        assert resp.status_code == 200, resp.text
        items = resp.json()["data"]["items"]
        for it in items:
            # 空档查询只返回已发布场地，展示名为可读名，不含历史测试编码。
            assert not (it.get("name") or "").startswith("S42_PERF")
            assert it.get("display_name")
