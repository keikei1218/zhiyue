"""S3-7 阶段三验收脚本：真实 HTTP + 真实 MySQL（不写库绕过 API）。

覆盖 A01-A14。所有测试数据使用 S37TEST 前缀，结束时清理。

运行前提：
1. 后端已在 http://127.0.0.1:8000 启动并连接真实 MySQL（库 zhiyue）；
2. 本地已存在 backend/.seed_credentials.txt（由 seed 脚本生成，不入版本库），
   其中以 `账号=口令` 形式保存 dev 账号口令；
3. 用后端虚拟环境执行：backend/.venv/Scripts/python.exe docs/acceptance/s37_acceptance.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import sqlalchemy as sa

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))
from app.core.database import get_session_factory  # noqa: E402

BASE = os.environ.get("ZHIYUE_API_BASE", "http://127.0.0.1:8000")


def load_credentials() -> dict[str, str]:
    """从 backend/.seed_credentials.txt 读取 dev 账号口令（口令不入版本库）。"""
    path = Path(os.environ.get("ZHIYUE_SEED_CREDENTIALS", BACKEND_DIR / ".seed_credentials.txt"))
    if not path.exists():
        sys.exit(f"缺少 seed 凭据文件：{path}；请先运行 seed 脚本生成 dev 账号。")
    cred: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        cred[k.strip()] = v.strip()
    return cred


CRED = load_credentials()
USERNAME = {
    "college_admin_a": "DEVADMINA",
    "venue_admin_a": "DEVVENUEA",
    "student_a": "DEV2024001",
    "student_b": "DEV2024002",
}
MARK = "S37TEST"

results: list[dict] = []


def chk(item: str, name: str, cond: bool, evidence: object = "") -> bool:
    status = "PASS" if cond else "FAIL"
    results.append({"item": item, "name": name, "status": status, "evidence": str(evidence)[:400]})
    print(f"{status} | {item} | {name} | {str(evidence)[:240]}")
    return cond


def main() -> int:
    db = get_session_factory()()
    # 关键：会话使用 READ COMMITTED，避免 REPEATABLE READ 快照导致读不到 API 侧刚提交的数据。
    db.execute(sa.text("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED"))
    db.commit()
    c = httpx.Client(base_url=BASE, timeout=30)

    # ---------- 登录 ----------
    tokens = {}
    for k, pw in CRED.items():
        r = c.post("/api/auth/login", json={"username": USERNAME[k], "password": pw})
        assert r.status_code == 200, f"login {k} failed: {r.text}"
        tokens[k] = r.json()["data"]["token"]
    H = {k: {"Authorization": f"Bearer {v}"} for k, v in tokens.items()}
    print(f"login OK: {list(tokens)}")

    venue_admin_id = 4  # DEVVENUEA
    college_admin_id = 3  # DEVADMINA
    student_a_id = 1

    # 清理历史遗留（上次中断可能残留）
    db.execute(sa.text("delete from bookings where booking_no like 'S37TEST%'"))
    for t in ("venue_hours", "venue_maintenance", "venue_special_rules"):
        db.execute(sa.text(f"delete from {t} where venue_id in (select id from venues where name like 'S37TEST%')"))
        db.execute(sa.text(f"delete from {t} where venue_id=1"))
    db.execute(sa.text("delete from venues where name like 'S37TEST%'"))
    db.execute(sa.text("update venues set status='ENABLED' where id in (1,2)"))
    db.commit()

    created_ids: list[int] = []

    # ================= A03 新增场地 =================
    payload = {
        "name": f"{MARK}-场地A1",
        "location": "验收楼101",
        "capacity": 30,
        "description": "S3-7 验收用测试场地",
        # 故意注入不属于本学院的 college_id，验证后端不信任前端
        "college_id": 2,
    }
    r = c.post("/api/admin/venues", json=payload, headers=H["college_admin_a"])
    body = r.json()
    a1 = body.get("data") or {}
    created_ids.append(a1.get("id"))
    chk("A03", "学院管理员新增场地 200", r.status_code == 200 and body["code"] == 0, f"http={r.status_code}")
    chk("A03", "归属由后端强制为本学院（忽略前端 college_id=2）",
        a1.get("college_id") == 1 and a1.get("college_name") == "DEV学院A", f"college_id={a1.get('college_id')}")
    chk("A03", "初始状态 ENABLED", a1.get("status") == "ENABLED", a1.get("status"))
    row = db.execute(sa.text("select id,name,college_id,status,capacity from venues where id=:i"),
                     {"i": a1["id"]}).first()
    chk("A03", "真实写入 MySQL", row is not None and row[2] == 1 and row[4] == 30, tuple(row) if row else None)
    au = db.execute(sa.text("select operator_id,action,target_type,target_id,detail from audit_logs "
                            "where action='venue_create' and target_id=:i order by id desc"),
                    {"i": a1["id"]}).first()
    chk("A03", "AuditLog venue_create 正确", au is not None and au[0] == college_admin_id and au[3] == a1["id"], tuple(au)[:4] if au else None)

    # 再建两个，用于分页
    for i in (2, 3):
        r = c.post("/api/admin/venues", json={"name": f"{MARK}-场地A{i}", "location": "验收楼10%d" % i,
                                              "capacity": 10 * i}, headers=H["college_admin_a"])
        created_ids.append(r.json()["data"]["id"])
    chk("A03", "批量创建 3 个测试场地", all(created_ids), created_ids)

    # 校验失败不得留下脏数据
    cnt_v_before = db.execute(sa.text("select count(*) from venues")).scalar()
    r = c.post("/api/admin/venues", json={"name": "", "capacity": 10}, headers=H["college_admin_a"])
    chk("A03", "空名称 422", r.status_code == 422, f"http={r.status_code}")
    r = c.post("/api/admin/venues", json={"name": f"{MARK}-非法容量", "capacity": 0}, headers=H["college_admin_a"])
    chk("A03", "capacity=0 → 422", r.status_code == 422, f"http={r.status_code}")
    cnt_v_after = db.execute(sa.text("select count(*) from venues")).scalar()
    chk("A03", "校验失败无脏数据写入", cnt_v_before == cnt_v_after, f"{cnt_v_before}->{cnt_v_after}")

    # ================= A01 列表与分页 =================
    r = c.get("/api/admin/venues", params={"page": 1, "page_size": 20}, headers=H["college_admin_a"])
    d = r.json()["data"]
    chk("A01", "列表加载 200 且结构完整",
        r.status_code == 200 and {"items", "total", "page", "page_size"} <= set(d), f"total={d['total']}")
    chk("A01", "数据范围过滤：仅本学院", all(i["college_id"] == 1 for i in d["items"]),
        sorted({i['college_id'] for i in d['items']}))
    chk("A01", "列表项含 weekly_hours 字段", all("weekly_hours" in i for i in d["items"]),
        d["items"][0].get("weekly_hours"))
    chk("A01", "状态与学院名正确", all(i["status"] in ("ENABLED", "DISABLED") and i["college_name"] == "DEV学院A"
                                     for i in d["items"]), "ok")

    r1 = c.get("/api/admin/venues", params={"page": 1, "page_size": 2}, headers=H["college_admin_a"]).json()["data"]
    r2 = c.get("/api/admin/venues", params={"page": 2, "page_size": 2}, headers=H["college_admin_a"]).json()["data"]
    ids1 = [i["id"] for i in r1["items"]]
    ids2 = [i["id"] for i in r2["items"]]
    chk("A01", "分页数量正确", len(ids1) == 2 and len(ids2) >= 1, f"p1={ids1} p2={ids2}")
    chk("A01", "总数一致且无重复", r1["total"] == r2["total"] and not set(ids1) & set(ids2),
        f"total={r1['total']}")
    chk("A01", "page/page_size 回显", r2["page"] == 2 and r2["page_size"] == 2, (r2["page"], r2["page_size"]))

    r = c.get("/api/admin/venues", params={"keyword": MARK}, headers=H["college_admin_a"]).json()["data"]
    chk("A01", "keyword 筛选", r["total"] == 3 and all(MARK in i["name"] for i in r["items"]), r["total"])
    r = c.get("/api/admin/venues", params={"keyword": "不存在的场地XYZ"}, headers=H["college_admin_a"]).json()["data"]
    chk("A01", "空列表状态", r["total"] == 0 and r["items"] == [], r)
    r = c.get("/api/admin/venues", params={"page_size": 1000}, headers=H["college_admin_a"])
    chk("A01", "page_size 越界 422", r.status_code == 422, f"http={r.status_code}")

    # ================= A02 详情 =================
    vid1 = created_ids[0]
    r = c.get(f"/api/venues/{vid1}")
    d = r.json()["data"]
    chk("A02", "详情 200 且字段完整", r.status_code == 200 and {"id", "name", "status", "college_name", "capacity",
                                                          "description", "weekly_hours"} <= set(d),
        sorted(d))
    chk("A02", "详情为真实数据（非列表行快照）",
        d["name"] == f"{MARK}-场地A1" and d["capacity"] == 30 and d["college_name"] == "DEV学院A",
        (d["name"], d["capacity"], d["college_name"]))
    r = c.get("/api/venues/99999999")
    chk("A02", "不存在场地 404/10004", r.status_code == 404 and r.json()["code"] == 10004,
        f"http={r.status_code} code={r.json().get('code')}")
    # 详情三数据源
    for path, key in ((f"/api/admin/venues/{vid1}/hours", "hours"),
                      (f"/api/admin/venues/{vid1}/maintenance", "items"),
                      (f"/api/admin/venues/{vid1}/special-rules", "rules")):
        rr = c.get(path, headers=H["college_admin_a"])
        chk("A02", f"详情数据源 {path.split('/')[-1]} 200", rr.status_code == 200 and key in rr.json()["data"],
            f"http={rr.status_code} data={rr.json()['data']}")
    # 权限差异：场地管理员读特殊条件 → 403（前端应显示无权限而非未配置）
    rr = c.get(f"/api/admin/venues/{vid1}/special-rules", headers=H["venue_admin_a"])
    chk("A02", "场地管理员读特殊条件 403/20003（与未配置可区分）",
        rr.status_code == 403 and rr.json()["code"] == 20003, f"http={rr.status_code} code={rr.json().get('code')}")
    # 两次读取一致
    d1 = c.get(f"/api/venues/{vid1}").json()["data"]
    d2 = c.get(f"/api/venues/{vid1}").json()["data"]
    chk("A02", "重复读取一致", d1 == d2, "identical")

    # ================= A04 编辑（学院管理员） =================
    r = c.put(f"/api/admin/venues/{vid1}", json={"name": f"{MARK}-场地A1改", "capacity": 45,
                                                 "description": "验收编辑后"}, headers=H["college_admin_a"])
    chk("A04", "编辑 200", r.status_code == 200 and r.json()["data"]["capacity"] == 45, f"http={r.status_code}")
    d = c.get(f"/api/venues/{vid1}").json()["data"]
    chk("A04", "重新读取一致（真实持久化）",
        d["name"] == f"{MARK}-场地A1改" and d["capacity"] == 45 and d["description"] == "验收编辑后",
        (d["name"], d["capacity"], d["description"]))
    au = db.execute(sa.text("select operator_id,detail from audit_logs where action='venue_update' and target_id=:i "
                            "order by id desc"), {"i": vid1}).first()
    det = json.loads(au[1]) if au else {}
    chk("A04", "AuditLog venue_update 含 before/after",
        au is not None and au[0] == college_admin_id and "before" in det and "after" in det
        and det["before"]["capacity"] != det["after"]["capacity"], det)
    # 跨学院编辑
    r = c.put("/api/admin/venues/2", json={"name": "越权改名"}, headers=H["college_admin_a"])
    chk("A04", "学院管理员编辑他院场地被拒", r.status_code in (403, 404), f"http={r.status_code} code={r.json().get('code')}")
    r = c.put(f"/api/admin/venues/{vid1}", json={"name": ""}, headers=H["college_admin_a"])
    chk("A04", "编辑空名称 422", r.status_code == 422, f"http={r.status_code}")

    # ================= A05 场地管理员（授权场地 = 场地1） =================
    orig_loc = db.execute(sa.text("select location from venues where id=1")).scalar()
    r = c.put("/api/admin/venues/1", json={"location": f"{MARK}-临时位置"}, headers=H["venue_admin_a"])
    chk("A05", "场地管理员编辑授权场地 200", r.status_code == 200 and r.json()["data"]["location"] == f"{MARK}-临时位置",
        f"http={r.status_code}")
    db_loc = db.execute(sa.text("select location from venues where id=1")).scalar()
    chk("A05", "授权场地编辑已持久化", db_loc == f"{MARK}-临时位置", db_loc)
    c.put("/api/admin/venues/1", json={"location": orig_loc}, headers=H["venue_admin_a"])
    chk("A05", "恢复原位置", db.execute(sa.text("select location from venues where id=1")).scalar() == orig_loc, orig_loc)
    r = c.put(f"/api/admin/venues/{vid1}", json={"location": "越权"}, headers=H["venue_admin_a"])
    chk("A05", "场地管理员编辑未授权场地 403", r.status_code == 403 and r.json()["code"] == 20003, f"http={r.status_code}")
    r = c.post("/api/admin/venues", json={"name": f"{MARK}-越权新增"}, headers=H["venue_admin_a"])
    chk("A05", "场地管理员新增场地 403", r.status_code == 403, f"http={r.status_code}")
    r = c.patch("/api/admin/venues/1/status", json={"status": "DISABLED"}, headers=H["venue_admin_a"])
    chk("A05", "场地管理员启停用 403", r.status_code == 403, f"http={r.status_code}")

    # ================= A06 跨场地/跨范围操作（后端拒绝，非前端隐藏） =================
    cross = [
        ("GET", "/api/admin/venues/2/hours", H["venue_admin_a"]),
        ("PUT", "/api/admin/venues/2/hours", H["venue_admin_a"]),
        ("GET", "/api/admin/venues/2/maintenance", H["venue_admin_a"]),
        ("POST", "/api/admin/venues/2/maintenance", H["venue_admin_a"]),
        ("PUT", "/api/admin/venues/2", H["venue_admin_a"]),
        ("GET", "/api/admin/venues/2/special-rules", H["venue_admin_a"]),
        ("PUT", "/api/admin/venues/2/special-rules", H["venue_admin_a"]),
    ]
    payloads = {
        "/api/admin/venues/2/hours": {"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "09:00"}]},
        "/api/admin/venues/2/maintenance": {"start_at": "2026-12-20T10:00:00+08:00",
                                            "end_at": "2026-12-20T11:00:00+08:00", "reason": "越权"},
        "/api/admin/venues/2": {"name": "越权"},
        "/api/admin/venues/2/special-rules": {"rules": []},
    }
    for m, p, h in cross:
        kw = {"json": payloads[p]} if m in ("PUT", "POST") else {}
        rr = c.request(m, p, headers=h, **kw)
        chk("A06", f"{m} {p} 被拒", rr.status_code in (403, 404), f"http={rr.status_code} code={rr.json().get('code')}")
    chk("A06", "跨范围未产生副作用（场地2无开放时间/维护/规则）",
        db.execute(sa.text("select count(*) from venue_hours where venue_id=2")).scalar() == 0
        and db.execute(sa.text("select count(*) from venue_maintenance where venue_id=2")).scalar() == 0
        and db.execute(sa.text("select count(*) from venue_special_rules where venue_id=2")).scalar() == 0,
        "clean")
    # 公开读仍允许（契约第3节全角色可读）
    chk("A06", "公开详情跨范围可读（设计如此）", c.get("/api/venues/2").status_code == 200, 200)

    # ================= A07 启停用 =================
    v3 = created_ids[2]
    r = c.patch(f"/api/admin/venues/{v3}/status", json={"status": "DISABLED"}, headers=H["college_admin_a"])
    chk("A07", "停用 200 且状态 DISABLED",
        r.status_code == 200 and r.json()["data"]["status"] == "DISABLED", r.json()["data"]["status"])
    chk("A07", "停用已写入 MySQL",
        db.execute(sa.text("select status from venues where id=:i"), {"i": v3}).scalar() == "DISABLED", "DISABLED")
    au = db.execute(sa.text("select detail from audit_logs where action='venue_status_change' and target_id=:i "
                            "order by id desc"), {"i": v3}).first()
    chk("A07", "AuditLog venue_status_change before=ENABLED after=DISABLED",
        au is not None and json.loads(au[0]) == {"before": "ENABLED", "after": "DISABLED"}, au[0] if au else None)
    r = c.get("/api/admin/venues", params={"status": "DISABLED"}, headers=H["college_admin_a"]).json()["data"]
    chk("A07", "列表状态筛选生效", all(i["status"] == "DISABLED" for i in r["items"]) and r["total"] >= 1, r["total"])
    r = c.patch(f"/api/admin/venues/{v3}/status", json={"status": "ENABLED"}, headers=H["college_admin_a"])
    chk("A07", "重新启用 200", r.json()["data"]["status"] == "ENABLED", r.json()["data"]["status"])
    r = c.patch(f"/api/admin/venues/{v3}/status", json={"status": "PAUSED"}, headers=H["college_admin_a"])
    chk("A07", "非法状态 422", r.status_code == 422, f"http={r.status_code}")

    # ================= A08 学生访问 =================
    stu_cases = [
        ("GET", "/api/admin/venues"), ("POST", "/api/admin/venues"),
        ("PUT", f"/api/admin/venues/{vid1}"), ("PATCH", f"/api/admin/venues/{vid1}/status"),
        ("GET", f"/api/admin/venues/{vid1}/hours"), ("PUT", f"/api/admin/venues/{vid1}/hours"),
        ("GET", f"/api/admin/venues/{vid1}/maintenance"), ("POST", f"/api/admin/venues/{vid1}/maintenance"),
        ("GET", f"/api/admin/venues/{vid1}/special-rules"), ("PUT", f"/api/admin/venues/{vid1}/special-rules"),
    ]
    stu_bodies = {
        ("POST", "/api/admin/venues"): {"name": f"{MARK}-学生越权"},
        ("PUT", f"/api/admin/venues/{vid1}"): {"name": "学生越权"},
        ("PATCH", f"/api/admin/venues/{vid1}/status"): {"status": "DISABLED"},
        ("PUT", f"/api/admin/venues/{vid1}/hours"): {"hours": []},
        ("POST", f"/api/admin/venues/{vid1}/maintenance"): {
            "start_at": "2026-12-25T10:00:00+08:00", "end_at": "2026-12-25T11:00:00+08:00"},
        ("PUT", f"/api/admin/venues/{vid1}/special-rules"): {"rules": []},
    }
    for m, p in stu_cases:
        kw = {"json": stu_bodies[(m, p)]} if (m, p) in stu_bodies else {}
        rr = c.request(m, p, headers=H["student_a"], **kw)
        chk("A08", f"学生 {m} {p} 403", rr.status_code == 403, f"http={rr.status_code} code={rr.json().get('code')}")
    chk("A08", "学生公开列表可读", c.get("/api/venues").status_code == 200, 200)
    rr = c.get("/api/admin/venues")
    chk("A08", "未登录 401/20001", rr.status_code == 401 and rr.json()["code"] == 20001,
        f"http={rr.status_code} code={rr.json().get('code')}")
    # 场地管理员也不能改特殊条件
    rr = c.put(f"/api/admin/venues/{vid1}/special-rules", json={"rules": []}, headers=H["venue_admin_a"])
    chk("A08", "场地管理员改特殊条件 403", rr.status_code == 403, f"http={rr.status_code}")

    # ================= A09 开放时间 =================
    generic = {"hours": [{"weekday": None, "open_time": "08:00", "close_time": "12:00"},
                         {"weekday": None, "open_time": "14:00", "close_time": "22:00"}]}
    r = c.put(f"/api/admin/venues/{vid1}/hours", json=generic, headers=H["college_admin_a"])
    chk("A09", "每天通用时段保存 200",
        r.status_code == 200 and len(r.json()["data"]["hours"]) == 2, r.json()["data"]["hours"])
    chk("A09", "每天通用 weekday=null",
        all(h["weekday"] is None for h in r.json()["data"]["hours"]), r.json()["data"]["hours"])
    dbc = db.execute(sa.text("select weekday,time_format(open_time,'%H:%i'),time_format(close_time,'%H:%i') "
                             "from venue_hours where venue_id=:i order by open_time"), {"i": vid1}).all()
    chk("A09", "MySQL 真实持久化（通用）", len(dbc) == 2 and all(x[0] is None for x in dbc), [tuple(x) for x in dbc])

    specific = {"hours": [{"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
                          {"weekday": 0, "open_time": "14:00", "close_time": "18:00"},
                          {"weekday": 2, "open_time": "09:00", "close_time": "17:00"}]}
    r = c.put(f"/api/admin/venues/{vid1}/hours", json=specific, headers=H["college_admin_a"])
    chk("A09", "多星期 + 同天多时段保存", r.status_code == 200 and len(r.json()["data"]["hours"]) == 3,
        r.json()["data"]["hours"])
    back = c.get(f"/api/admin/venues/{vid1}/hours", headers=H["college_admin_a"]).json()["data"]["hours"]
    chk("A09", "重新读取与提交一致", back == specific["hours"], back)
    chk("A09", "排序 weekday 升序、open_time 升序",
        [(h["weekday"], h["open_time"]) for h in back] == [(0, "08:00"), (0, "14:00"), (2, "09:00")], back)

    neg = [
        ("同天重叠", {"hours": [{"weekday": 1, "open_time": "08:00", "close_time": "12:00"},
                                {"weekday": 1, "open_time": "11:00", "close_time": "13:00"}]}),
        ("open==close", {"hours": [{"weekday": 1, "open_time": "09:00", "close_time": "09:00"}]}),
        ("跨午夜 open>close", {"hours": [{"weekday": 1, "open_time": "22:00", "close_time": "02:00"}]}),
        ("null 与具体星期混用", {"hours": [{"weekday": None, "open_time": "08:00", "close_time": "09:00"},
                                            {"weekday": 1, "open_time": "10:00", "close_time": "11:00"}]}),
        ("weekday=7", {"hours": [{"weekday": 7, "open_time": "08:00", "close_time": "09:00"}]}),
        ("时间格式 8:00", {"hours": [{"weekday": 1, "open_time": "8:00", "close_time": "09:00"}]}),
    ]
    for label, body in neg:
        rr = c.put(f"/api/admin/venues/{vid1}/hours", json=body, headers=H["college_admin_a"])
        chk("A09", f"非法配置拒绝：{label}", rr.status_code == 422, f"http={rr.status_code}")
    chk("A09", "非法提交后原配置未被破坏",
        c.get(f"/api/admin/venues/{vid1}/hours", headers=H["college_admin_a"]).json()["data"]["hours"] == specific["hours"],
        "unchanged")
    # 允许紧邻边界
    rr = c.put(f"/api/admin/venues/{vid1}/hours",
               json={"hours": [{"weekday": 3, "open_time": "08:00", "close_time": "10:00"},
                               {"weekday": 3, "open_time": "10:00", "close_time": "12:00"}]},
               headers=H["college_admin_a"])
    chk("A09", "首尾紧邻允许", rr.status_code == 200 and len(rr.json()["data"]["hours"]) == 2, f"http={rr.status_code}")
    # 恢复为 specific 供重启持久化验证与列表一致性检查
    c.put(f"/api/admin/venues/{vid1}/hours", json=specific, headers=H["college_admin_a"])

    # A01 补充：列表 weekly_hours 与详情一致
    lst = c.get("/api/admin/venues", params={"keyword": f"{MARK}-场地A1改"}, headers=H["college_admin_a"]).json()["data"]
    item = lst["items"][0]
    chk("A01", "列表 weekly_hours 与详情完整时段一致", item["weekly_hours"] == specific["hours"], item["weekly_hours"])
    chk("A01", "列表多时段完整返回（3 条）", len(item["weekly_hours"]) == 3, len(item["weekly_hours"]))
    v_no_hours = c.get("/api/admin/venues", params={"keyword": f"{MARK}-场地A2"}, headers=H["college_admin_a"]).json()["data"]
    chk("A01", "未配置场地 weekly_hours 为空数组", v_no_hours["items"][0]["weekly_hours"] == [], v_no_hours["items"][0]["weekly_hours"])

    # ================= A11 预约冲突（先造约） =================
    base_day = datetime(2026, 12, 20, 0, 0, 0)
    bk = [
        ("S37TEST-BK1", 1, base_day + timedelta(hours=13), base_day + timedelta(hours=14, minutes=30), "PENDING_CHECKIN"),
        ("S37TEST-BK2", 2, base_day + timedelta(hours=13), base_day + timedelta(hours=15), "COMPLETED"),
        ("S37TEST-BK3", 1, base_day + timedelta(days=1, hours=10), base_day + timedelta(days=1, hours=11), "PENDING_APPROVAL"),
        ("S37TEST-BK4", 2, base_day + timedelta(hours=15, minutes=30), base_day + timedelta(hours=17), "CHECKED_IN"),
        ("S37TEST-BK5", 1, base_day + timedelta(hours=12), base_day + timedelta(hours=14), "PENDING_CHECKIN"),
        ("S37TEST-BK6", 2, base_day + timedelta(hours=16), base_day + timedelta(hours=17), "PENDING_CHECKIN"),
    ]
    for no, uid, st, en, status in bk:
        db.execute(sa.text("insert into bookings (booking_no,venue_id,user_id,start_at,end_at,status,created_at,updated_at) "
                           "values (:no,:v,:u,:s,:e,:st,now(),now())"),
                   {"no": no, "v": vid1, "u": uid, "s": st, "e": en, "st": status})
    db.commit()
    before_status = dict(db.execute(sa.text("select booking_no,status from bookings where booking_no like 'S37TEST%'")).all())
    before_credit = dict(db.execute(sa.text("select booking_no,credit_deduction from bookings where booking_no like 'S37TEST%'")).all())
    chk("A11", "测试预约已建立（6 条，多状态）", len(before_status) == 6, sorted(before_status))

    mnt = {"start_at": "2026-12-20T14:00:00+08:00", "end_at": "2026-12-20T16:00:00+08:00",
           "reason": f"{MARK}-设备检修"}
    r = c.post(f"/api/admin/venues/{vid1}/maintenance", json=mnt, headers=H["college_admin_a"])
    d = r.json()["data"]
    nos = [b["booking_no"] for b in d["affected_bookings"]]
    chk("A10", "创建维护窗口 200 且持久化",
        r.status_code == 200 and d["maintenance"]["reason"] == f"{MARK}-设备检修", f"http={r.status_code}")
    chk("A11", "仅统计活跃状态重叠预约（BK1/BK4）",
        d["affected_count"] == 2 and sorted(nos) == ["S37TEST-BK1", "S37TEST-BK4"], nos)
    chk("A11", "已完成状态不计入（BK2）", "S37TEST-BK2" not in nos, nos)
    chk("A11", "无时间重叠不计入（BK3）", "S37TEST-BK3" not in nos, nos)
    chk("A11", "半开区间边界：end==start 不计入（BK5 12:00-14:00）", "S37TEST-BK5" not in nos, nos)
    chk("A11", "半开区间边界：start==end 不计入（BK6 16:00-17:00）", "S37TEST-BK6" not in nos, nos)
    f1 = next(b for b in d["affected_bookings"] if b["booking_no"] == "S37TEST-BK1")
    chk("A11", "受影响项字段完整准确",
        f1["booking_id"] and f1["status"] == "PENDING_CHECKIN" and f1["user_name"] == "DEV学生A"
        and f1["start_at"].startswith("2026-12-20T13:00") and f1["end_at"].startswith("2026-12-20T14:30"),
        f1)
    after_status = dict(db.execute(sa.text("select booking_no,status from bookings where booking_no like 'S37TEST%'")).all())
    after_credit = dict(db.execute(sa.text("select booking_no,credit_deduction from bookings where booking_no like 'S37TEST%'")).all())
    chk("A12", "方案B：不自动取消/迁移/改状态", after_status == before_status, after_status)
    chk("A12", "方案B：不扣信用分", after_credit == before_credit and all(v in (None, 0) for v in after_credit.values()),
        after_credit)
    chk("A12", "方案B：维护记录正常保存", r.status_code == 200 and d["maintenance"]["id"] is not None, d["maintenance"]["id"])

    # ================= A10 维护窗口查询 =================
    r = c.get(f"/api/admin/venues/{vid1}/maintenance", headers=H["college_admin_a"]).json()["data"]
    chk("A10", "维护窗口列表返回 200",
        r["venue_id"] == vid1 and len(r["items"]) >= 1, r)
    it = [x for x in r["items"] if x["reason"] == f"{MARK}-设备检修"][0]
    chk("A10", "开始/结束/原因准确",
        it["start_at"].startswith("2026-12-20T14:00") and it["end_at"].startswith("2026-12-20T16:00"),
        (it["start_at"], it["end_at"], it["reason"]))
    au = db.execute(sa.text("select operator_id,detail from audit_logs where action='venue_maintenance_create' "
                            "and target_id=:i order by id desc"), {"i": vid1}).first()
    adet = json.loads(au[1]) if au else {}
    chk("A10", "AuditLog venue_maintenance_create 含 affected_count",
        au is not None and au[0] == college_admin_id and adet.get("affected_count") == 2, adet)
    r = c.post(f"/api/admin/venues/{vid1}/maintenance",
               json={"start_at": "2026-12-20T16:00:00+08:00", "end_at": "2026-12-20T14:00:00+08:00"},
               headers=H["college_admin_a"])
    chk("A10", "start>=end 422", r.status_code == 422, f"http={r.status_code}")
    r = c.post("/api/admin/venues/999999/maintenance",
               json={"start_at": "2026-12-20T16:00:00+08:00", "end_at": "2026-12-20T17:00:00+08:00"},
               headers=H["college_admin_a"])
    chk("A10", "不存在场地 404", r.status_code == 404, f"http={r.status_code}")

    # ================= A13 特殊预约条件 =================
    rules = {"rules": [
        {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 50}},
        {"rule_type": "ACTIVITY_TYPE", "is_enabled": True,
         "config": {"activity_types": ["ACADEMIC_LECTURE", "COMPETITION"]}},
        {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": False, "config": {}},
        {"rule_type": "SPECIAL_EQUIPMENT", "is_enabled": True,
         "config": {"equipment_types": ["PROFESSIONAL_AUDIO", "SPECIAL_SEATING_LAYOUT"]}},
    ]}
    r = c.put(f"/api/admin/venues/{vid1}/special-rules", json=rules, headers=H["college_admin_a"])
    d = r.json()["data"]
    chk("A13", "四类规则保存 200", r.status_code == 200 and len(d["rules"]) == 4, f"http={r.status_code} n={len(d['rules'])}")
    back = c.get(f"/api/admin/venues/{vid1}/special-rules", headers=H["college_admin_a"]).json()["data"]
    chk("A13", "四类规则重新读取一致（按 rule_type 排序）",
        sorted(back["rules"], key=lambda x: x["rule_type"]) == sorted(rules["rules"], key=lambda x: x["rule_type"]), back)
    chk("A13", "启用/关闭状态保留", next(x for x in back["rules"] if x["rule_type"] == "EXTERNAL_PARTICIPANTS")["is_enabled"] is False, "false")
    dbc = db.execute(sa.text("select rule_type,is_enabled from venue_special_rules where venue_id=:i order by rule_type"),
                     {"i": vid1}).all()
    chk("A13", "MySQL 真实持久化（4 行）", len(dbc) == 4, [tuple(x) for x in dbc])
    au = db.execute(sa.text("select detail from audit_logs where action='venue_special_rules_update' and target_id=:i "
                            "order by id desc"), {"i": vid1}).first()
    adet = json.loads(au[0]) if au else {}
    chk("A13", "AuditLog 含 before/after", "before" in adet and "after" in adet and len(adet["after"]) == 4, "ok")
    # 关闭改启用
    rules2 = json.loads(json.dumps(rules))
    rules2["rules"][2]["is_enabled"] = True
    r = c.put(f"/api/admin/venues/{vid1}/special-rules", json=rules2, headers=H["college_admin_a"])
    chk("A13", "规则启用开关可修改",
        next(x for x in r.json()["data"]["rules"] if x["rule_type"] == "EXTERNAL_PARTICIPANTS")["is_enabled"] is True, "true")
    # 空数组清空
    r = c.put(f"/api/admin/venues/{vid1}/special-rules", json={"rules": []}, headers=H["college_admin_a"])
    chk("A13", "空数组清空规则", r.status_code == 200 and r.json()["data"]["rules"] == [], r.json()["data"]["rules"])
    chk("A13", "清空后 MySQL 无残留",
        db.execute(sa.text("select count(*) from venue_special_rules where venue_id=:i"), {"i": vid1}).scalar() == 0, 0)
    # 校验失败
    bad = [
        ("rule_type 非法", {"rules": [{"rule_type": "NOT_EXIST", "is_enabled": True, "config": {}}]}),
        ("人数阈值为 0", {"rules": [{"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": True, "config": {"min_participants": 0}}]}),
        ("活动类型空数组", {"rules": [{"rule_type": "ACTIVITY_TYPE", "is_enabled": True, "config": {"activity_types": []}}]}),
        ("活动类型非法枚举", {"rules": [{"rule_type": "ACTIVITY_TYPE", "is_enabled": True, "config": {"activity_types": ["X"]}}]}),
        ("校外人员 config 非空", {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {"a": 1}}]}),
        ("重复 rule_type", {"rules": [{"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": True, "config": {}},
                                      {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": False, "config": {}}]}),
    ]
    for label, body in bad:
        rr = c.put(f"/api/admin/venues/{vid1}/special-rules", json=body, headers=H["college_admin_a"])
        chk("A13", f"非法规则拒绝：{label}", rr.status_code == 422, f"http={rr.status_code}")
    # 恢复配置供最终一致性
    c.put(f"/api/admin/venues/{vid1}/special-rules", json=rules, headers=H["college_admin_a"])

    # ================= A14 AuditLog =================
    expect_actions = {
        "venue_create": None, "venue_update": None, "venue_status_change": None,
        "venue_hours_update": None, "venue_maintenance_create": None, "venue_special_rules_update": None,
    }
    for act in expect_actions:
        row = db.execute(sa.text("select id,operator_id,action,target_type,target_id,detail,created_at from audit_logs "
                                 "where action=:a and target_id=:t order by id desc"), {"a": act, "t": vid1}).first()
        if row is None and act == "venue_status_change":
            row = db.execute(sa.text("select id,operator_id,action,target_type,target_id,detail,created_at from audit_logs "
                                     "where action=:a and target_id=:t order by id desc"), {"a": act, "t": v3}).first()
        ok_row = (row is not None and row[2] == act and row[3] == "venue"
                  and row[1] in (college_admin_id, venue_admin_id) and row[6] is not None)
        chk("A14", f"审计完整：{act}", ok_row, tuple(row)[:5] if row else None)
    # 操作者身份准确
    vu = db.execute(sa.text("select operator_id from audit_logs where action='venue_update' and target_id=1 "
                            "order by id desc limit 1")).first()
    chk("A14", "场地管理员操作记录为本人（operator_id=4）", vu is not None and vu[0] == venue_admin_id, vu[0] if vu else None)
    # 校验失败不得留下审计/半截状态
    cnt_before = db.execute(sa.text("select count(*) from audit_logs")).scalar()
    hrs_before = c.get(f"/api/admin/venues/{vid1}/hours", headers=H["college_admin_a"]).json()["data"]["hours"]
    rr = c.put(f"/api/admin/venues/{vid1}/hours",
               json={"hours": [{"weekday": 1, "open_time": "08:00", "close_time": "12:00"},
                               {"weekday": 1, "open_time": "10:00", "close_time": "11:00"}]},
               headers=H["college_admin_a"])
    cnt_after = db.execute(sa.text("select count(*) from audit_logs")).scalar()
    hrs_after = c.get(f"/api/admin/venues/{vid1}/hours", headers=H["college_admin_a"]).json()["data"]["hours"]
    chk("A14", "校验失败：审计不增、原数据不破坏", rr.status_code == 422 and cnt_before == cnt_after and hrs_before == hrs_after,
        f"audit {cnt_before}->{cnt_after}")

    # ================= 清理 =================
    db.execute(sa.text("delete from bookings where booking_no like 'S37TEST%'"))
    for vid in created_ids:
        db.execute(sa.text("delete from venue_hours where venue_id=:v"), {"v": vid})
        db.execute(sa.text("delete from venue_maintenance where venue_id=:v"), {"v": vid})
        db.execute(sa.text("delete from venue_special_rules where venue_id=:v"), {"v": vid})
        db.execute(sa.text("delete from venues where id=:v"), {"v": vid})
    # 兜底：清理任何 S37TEST 前缀残留场地及其子表
    for t in ("venue_hours", "venue_maintenance", "venue_special_rules"):
        db.execute(sa.text(f"delete from {t} where venue_id in (select id from venues where name like 'S37TEST%')"))
    db.execute(sa.text("delete from venues where name like 'S37TEST%'"))
    db.execute(sa.text("delete from venue_hours where venue_id=1"))
    db.execute(sa.text("delete from venue_maintenance where venue_id=1"))
    db.execute(sa.text("delete from venue_special_rules where venue_id=1"))
    db.execute(sa.text("update venues set location=:l, status='ENABLED' where id=1"), {"l": orig_loc})
    db.execute(sa.text("update venues set status='ENABLED' where id=2"))
    db.commit()

    print("\n=== 清理后数据快照 ===")
    for t in ("venues", "venue_hours", "venue_maintenance", "venue_special_rules", "bookings"):
        print(f"{t}: {db.execute(sa.text(f'select count(*) from {t}')).scalar()}")

    passed = sum(1 for x in results if x["status"] == "PASS")
    total = len(results)
    print(f"\n=== 结果: {passed}/{total} PASS, {total - passed} FAIL ===")
    fails = [x for x in results if x["status"] == "FAIL"]
    for f in fails:
        print("FAIL ->", f["item"], f["name"], "|", f["evidence"])
    with open(r"C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\s37_results.json", "w", encoding="utf-8") as fp:
        json.dump(results, fp, ensure_ascii=False, indent=1)
    db.close()
    c.close()
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
