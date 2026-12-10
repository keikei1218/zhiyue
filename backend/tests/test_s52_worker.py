"""S5-2：独立 worker 进程机制 / 故障恢复 / 幂等（真实 MySQL）。

覆盖：配置与作用域、advisory lock 单实例与连接断开自动释放、正常启停与重启、
状态文件统计与最后成功扫描时间、单条失败不阻断、重复扫描不重复结算、
worker 运行期间签到保护、停止 worker 不影响 FastAPI、日志不泄露敏感信息。
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_engine, get_session_factory
from app.core.time_utils import now_shanghai
from app.main import app
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.booking_status import (
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_CHECKIN,
)
from app.models.credit import CreditRecord
from app.models.no_show import NoShowSettlement
from app.tasks import no_show as worker_mod
from app.tasks.no_show import (
    EXIT_CONFIG_ERROR,
    EXIT_LOCK_BUSY,
    EXIT_OK,
    PRODUCTION_SCOPE,
    ScopeConfigError,
    acquire_single_instance_lock,
    build_worker_config,
    find_candidates,
    load_worker_scope,
    lock_still_held,
    release_single_instance_lock,
    run_worker,
    scan_once,
)
from tests._s52_fixtures import session

client = TestClient(app)
SESSION_FACTORY = get_session_factory()


def _eligible_bookings(ctx, count: int):
    """创建 count 条已超过签到窗口的 S52T_ 测试预约，返回 (bookings, now)。"""
    now = now_shanghai()
    v = ctx.venue(f"Vworker{len(ctx.venue_ids)}")
    u = ctx.user(f"Uworker{len(ctx.user_ids)}")
    out = []
    for i in range(count):
        start = now - timedelta(minutes=30 + i)
        out.append(ctx.booking(
            venue_id=v.id, user_id=u.id,
            start_at=start, end_at=start + timedelta(minutes=30),
            status=BOOKING_STATUS_PENDING_CHECKIN,
        ))
    return out, now


def _counts(booking_id: int) -> dict:
    s = session()
    try:
        return {
            "status": s.get(Booking, booking_id).status,
            "credit": s.query(CreditRecord).filter(
                CreditRecord.related_booking_id == booking_id,
                CreditRecord.type == "NO_SHOW",
            ).count(),
            "audit": s.query(AuditLog).filter(
                AuditLog.target_type == "booking",
                AuditLog.target_id == booking_id,
                AuditLog.action == "booking_no_show",
            ).count(),
            "settlement": s.query(NoShowSettlement).filter(
                NoShowSettlement.booking_id == booking_id,
            ).count(),
        }
    finally:
        s.close()


# --------------------------------------------------------------------------
# 1. 配置 / 作用域
# --------------------------------------------------------------------------
def test_worker_config_env_and_cli_overrides(monkeypatch):
    monkeypatch.setenv("NO_SHOW_SCAN_INTERVAL_SECONDS", "45")
    monkeypatch.setenv("NO_SHOW_BATCH_SIZE", "7")
    cfg = build_worker_config(app_env="development")
    assert cfg.interval_seconds == 45.0
    assert cfg.batch_size == 7
    assert cfg.app_env == "development"

    cfg2 = build_worker_config(app_env="test", interval_seconds=0, batch_size=3)
    assert cfg2.interval_seconds == 0.0 and cfg2.batch_size == 3

    # 非法环境变量回退到默认值，不崩溃。
    monkeypatch.setenv("NO_SHOW_SCAN_INTERVAL_SECONDS", "not-a-number")
    assert build_worker_config(app_env="development").interval_seconds == 60.0


def test_scope_is_env_gated_and_fail_closed(tmp_path):
    assert load_worker_scope("production") == PRODUCTION_SCOPE
    with pytest.raises(ScopeConfigError):
        load_worker_scope("staging")
    with pytest.raises(ScopeConfigError):
        load_worker_scope("development", scope_file=tmp_path / "missing.json")

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"applies_to_envs": ["development"],
                               "excluded_booking_ids": []}), encoding="utf-8")
    with pytest.raises(ScopeConfigError):
        load_worker_scope("development", scope_file=bad)


def test_unknown_app_env_worker_refuses_to_start():
    with pytest.raises(ScopeConfigError):
        build_worker_config(app_env="unknown-env")


# --------------------------------------------------------------------------
# 2. MySQL advisory lock 单实例 / 连接生命周期
# --------------------------------------------------------------------------
def test_advisory_lock_single_instance_and_release():
    engine = get_engine()
    name = "zhiyue:test:" + uuid.uuid4().hex[:10]
    c1, c2 = engine.connect(), engine.connect()
    try:
        assert acquire_single_instance_lock(c1, name) is True
        assert acquire_single_instance_lock(c2, name) is False
        assert lock_still_held(c1, name) is True
        assert lock_still_held(c2, name) is False
        release_single_instance_lock(c1, name)
        assert acquire_single_instance_lock(c2, name) is True
        assert lock_still_held(c2, name) is True
        release_single_instance_lock(c2, name)
        assert lock_still_held(c2, name) is False
    finally:
        c1.close()
        c2.close()


def test_advisory_lock_auto_released_when_connection_dies():
    """连接物理断开后 MySQL 自动释放锁，新进程可以立即接管。"""
    engine = get_engine()
    name = "zhiyue:test:" + uuid.uuid4().hex[:10]
    c1 = engine.connect()
    assert acquire_single_instance_lock(c1, name) is True
    c1.invalidate()  # 丢弃底层 DBAPI 连接，等价于进程崩溃 / 网络断开
    c1.close()
    c2 = engine.connect()
    try:
        assert acquire_single_instance_lock(c2, name) is True
        release_single_instance_lock(c2, name)
    finally:
        c2.close()


def test_second_worker_exits_when_lock_is_busy(s52_ctx, tmp_path):
    config = build_worker_config(
        app_env="development", interval_seconds=0, lock_name="zhiyue:test:" + uuid.uuid4().hex[:10],
    )
    holder = get_engine().connect()
    try:
        assert acquire_single_instance_lock(holder, config.lock_name) is True
        code = run_worker(
            engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
            max_scans=1, status_file=tmp_path / "status.json", worker_id="second",
        )
        assert code == EXIT_LOCK_BUSY
    finally:
        release_single_instance_lock(holder, config.lock_name)
        holder.close()


# --------------------------------------------------------------------------
# 3. worker 启停 / 重启 / 状态文件 / 统计
# --------------------------------------------------------------------------
def test_worker_start_stop_restart_and_status_file(s52_ctx, tmp_path, caplog):
    config = build_worker_config(
        app_env="development", interval_seconds=0,
        lock_name="zhiyue:test:" + uuid.uuid4().hex[:10],
    )
    status_file = tmp_path / "status.json"
    with caplog.at_level(logging.INFO, logger="no_show.worker"):
        code1 = run_worker(
            engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
            max_scans=2, status_file=status_file, worker_id="w1",
        )
    assert code1 == EXIT_OK
    st1 = json.loads(status_file.read_text(encoding="utf-8"))
    assert st1["health"] == "stopped" and st1["exit_code"] == EXIT_OK
    assert st1["scans"] == 2 and st1["last_success_scan_at"]
    assert all(k in st1 for k in ("settled", "skipped", "failed", "app_env", "pid"))

    events = [json.loads(r.getMessage())["event"] for r in caplog.records
              if r.name == "no_show.worker"]
    assert "worker_started" in events and "scan_finished" in events and "worker_stopped" in events

    # 重启：同一状态文件、同一配置，仍可正常启动并退出，不残留锁。
    code2 = run_worker(
        engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
        max_scans=1, status_file=status_file, worker_id="w2",
    )
    assert code2 == EXIT_OK
    st2 = json.loads(status_file.read_text(encoding="utf-8"))
    assert st2["health"] == "stopped" and st2["worker_id"] == "w2"


def test_scan_stats_and_restart_do_not_double_settle(s52_ctx):
    bookings, now = _eligible_bookings(s52_ctx, 3)
    ids = {b.id for b in bookings}
    config = build_worker_config(
        app_env="development", interval_seconds=0,
        candidate_booking_ids=ids,
    )
    s = session()
    try:
        assert set(find_candidates(s, config=config, now=now)) == ids
    finally:
        s.close()

    stats = scan_once(SESSION_FACTORY, config, now=now, scan_no=1)
    assert stats.candidates == 3 and stats.settled == 3
    assert stats.skipped == 0 and stats.failed == 0 and stats.ok is True
    assert set(stats.settled_ids) == ids
    for b in bookings:
        assert _counts(b.id) == {
            "status": BOOKING_STATUS_NO_SHOW, "credit": 1, "audit": 1, "settlement": 1,
        }

    # 模拟任务重启 / 重复扫描：候选为空，无任何重复扣分。
    stats2 = scan_once(SESSION_FACTORY, config, now=now, scan_no=2)
    assert stats2.candidates == 0 and stats2.settled == 0
    for b in bookings:
        assert _counts(b.id)["settlement"] == 1


def test_single_booking_failure_does_not_block_others(s52_ctx):
    bookings, now = _eligible_bookings(s52_ctx, 3)
    ids = {b.id for b in bookings}
    bad_id = bookings[1].id
    config = build_worker_config(
        app_env="development", interval_seconds=0, candidate_booking_ids=ids,
    )
    real_settle = worker_mod.settle_no_show

    def flaky(db, booking_id, *, now=None):
        if booking_id == bad_id:
            raise RuntimeError("injected worker failure")
        return real_settle(db, booking_id, now=now)

    with patch.object(worker_mod, "settle_no_show", flaky):
        stats = scan_once(SESSION_FACTORY, config, now=now, scan_no=1)

    assert stats.settled == 2 and stats.failed == 1 and stats.ok is False
    assert stats.failed_ids == [bad_id]
    assert _counts(bad_id)["status"] == BOOKING_STATUS_PENDING_CHECKIN
    assert _counts(bad_id)["credit"] == 0
    for b in (bookings[0], bookings[2]):
        assert _counts(b.id)["status"] == BOOKING_STATUS_NO_SHOW

    # 下轮扫描重试失败项，仍然只结算一次。
    stats2 = scan_once(SESSION_FACTORY, config, now=now, scan_no=2)
    assert stats2.candidates == 1 and stats2.settled == 1
    assert _counts(bad_id)["settlement"] == 1


def test_targeted_scan_never_touches_legacy_11132(s52_ctx):
    """development 定向扫描也必须遵守精确排除名单。"""
    config = build_worker_config(
        app_env="development", interval_seconds=0, candidate_booking_ids={11132},
    )
    s = session()
    try:
        assert find_candidates(s, config=config, now=now_shanghai()) == []
    finally:
        s.close()
    stats = scan_once(SESSION_FACTORY, config, now=now_shanghai(), scan_no=1)
    assert stats.candidates == 0 and stats.settled == 0
    s = session()
    try:
        b = s.get(Booking, 11132)
        assert b.status == BOOKING_STATUS_PENDING_CHECKIN
        assert b.check_in_at is None
    finally:
        s.close()


# --------------------------------------------------------------------------
# 4. 故障恢复 / 隔离 / 日志安全
# --------------------------------------------------------------------------
def test_worker_stop_does_not_affect_fastapi(s52_ctx, tmp_path):
    config = build_worker_config(
        app_env="development", interval_seconds=0,
        lock_name="zhiyue:test:" + uuid.uuid4().hex[:10],
    )
    before = client.get("/api/health")
    assert before.status_code == 200 and before.json()["data"]["status"] == "ok"
    code = run_worker(
        engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
        max_scans=1, status_file=tmp_path / "status.json",
    )
    assert code == EXIT_OK
    after = client.get("/api/health")
    assert after.status_code == 200 and after.json()["data"]["database"]["available"] is True


def test_committed_settlement_survives_worker_restart(s52_ctx, tmp_path):
    """事务已 commit 但客户端未收到结果：重启后重复扫描不得重复扣分。"""
    bookings, now = _eligible_bookings(s52_ctx, 1)
    bid = bookings[0].id
    config = build_worker_config(
        app_env="development", interval_seconds=0,
        candidate_booking_ids={bid},
        lock_name="zhiyue:test:" + uuid.uuid4().hex[:10],
    )
    code = run_worker(
        engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
        max_scans=1, status_file=tmp_path / "status.json",
    )
    assert code == EXIT_OK
    assert _counts(bid)["settlement"] == 1

    code2 = run_worker(
        engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
        max_scans=1, status_file=tmp_path / "status2.json",
    )
    assert code2 == EXIT_OK
    assert _counts(bid) == {
        "status": BOOKING_STATUS_NO_SHOW, "credit": 1, "audit": 1, "settlement": 1,
    }


def test_structured_logs_never_contain_secrets(s52_ctx, caplog, tmp_path):
    """日志只写 ID / 计数 / 原因，不输出 QR token / 口令 / JWT Secret / 数据库密码。"""
    from app.core.config import settings

    bookings, _ = _eligible_bookings(s52_ctx, 1)
    cred = s52_ctx.credential(bookings[0].venue_id)
    config = build_worker_config(
        app_env="development", interval_seconds=0,
        candidate_booking_ids={bookings[0].id},
        lock_name="zhiyue:test:" + uuid.uuid4().hex[:10],
    )
    with caplog.at_level(logging.INFO, logger="no_show.worker"):
        code = run_worker(
            engine=get_engine(), session_factory=SESSION_FACTORY, config=config,
            max_scans=1, status_file=tmp_path / "status.json",
        )
    assert code == EXIT_OK

    records = [r for r in caplog.records if r.name == "no_show.worker"]
    assert [json.loads(r.getMessage())["event"] for r in records][0] == "worker_started"
    text = "\n".join(r.getMessage() for r in records)
    # 敏感值只在内存中比对，不写入测试文件。
    for secret in (cred.token, settings.database_url, settings.jwt_secret):
        if secret:
            assert secret not in text
    for r in records:
        payload = json.loads(r.getMessage())
        assert "event" in payload and "ts" in payload
        assert not any(
            k in payload for k in ("token", "password", "jwt_secret", "database_url")
        )
