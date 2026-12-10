"""S5-2：NO_SHOW 自动爽约结算业务边界（真实 MySQL）。

时间测试使用「受控 clock」：按固定 now 构造历史预约，并把 now 显式传给
``settle_no_show``，不等待真实 20 分钟。所有测试数据使用 ``S52T_<run_id>``
独立标识，按 ID 精确回收。

覆盖：19min / +20min / >+20min 边界、状态排除、check_in_at 一致性、
积分 100/10、≤50 触发 7 天停权、已有停权不重复、审计与流水一致、
事务中途失败回滚、双 worker 幂等、worker 运行期间完成签到、
NO_SHOW 后 GET /api/venues/available 确认时段释放、历史 15 条隔离。
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, time, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.time_utils import now_shanghai
from app.main import app
from app.models.audit_log import AuditLog
from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_REJECTED,
    CONFLICT_BOOKING_STATUSES,
)
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.models.user import User
from app.services import no_show_service
from app.services.booking_service import checkin_booking
from app.services.no_show_service import (
    AUDIT_ACTION_NO_SHOW,
    CREDIT_TYPE_NO_SHOW,
    OUTCOME_ERROR,
    OUTCOME_SETTLED,
    OUTCOME_SKIPPED_ALREADY_SETTLED,
    OUTCOME_SKIPPED_CHECKED_IN,
    OUTCOME_SKIPPED_INCONSISTENT,
    OUTCOME_SKIPPED_STATE,
    OUTCOME_SKIPPED_TOO_EARLY,
    NoShowResult,
    no_show_deadline,
    settle_no_show,
)
from app.tasks.no_show import (
    build_worker_config,
    find_candidates,
    load_worker_scope,
)
from tests._s52_fixtures import session

client = TestClient(app)


# --------------------------------------------------------------------------
# 工具
# --------------------------------------------------------------------------
def _mk_booking(ctx, *, minutes_since_start=21, status=BOOKING_STATUS_PENDING_CHECKIN,
               user=None, venue=None, check_in_at=None, start_at=None, end_at=None,
               hours=None):
    """构造预约并返回 (booking, now)。minutes_since_start 为 now 相对 start 的分钟数。"""
    now = now_shanghai()
    if start_at is None:
        start_at = now - timedelta(minutes=minutes_since_start)
    if end_at is None:
        end_at = start_at + timedelta(minutes=30)
    v = venue or ctx.venue(f"V{len(ctx.venue_ids)}", **(hours or {}))
    u = user or ctx.user(f"U{len(ctx.user_ids)}")
    b = ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=start_at, end_at=end_at,
        status=status, check_in_at=check_in_at,
    )
    return b, now, v, u


def _settle(booking_id: int, now: datetime) -> NoShowResult:
    s = session()
    try:
        return settle_no_show(s, booking_id, now=now)
    finally:
        s.close()


def _score(user_id: int) -> CreditAccount:
    s = session()
    try:
        a = s.query(CreditAccount).filter(CreditAccount.user_id == user_id).one()
        s.expunge(a)
        return a
    finally:
        s.close()


def _counts(booking_id: int, user_id: int) -> dict:
    s = session()
    try:
        return {
            "credit": s.query(CreditRecord).filter(
                CreditRecord.related_booking_id == booking_id,
                CreditRecord.type == CREDIT_TYPE_NO_SHOW,
            ).count(),
            "audit": s.query(AuditLog).filter(
                AuditLog.target_type == "booking",
                AuditLog.target_id == booking_id,
                AuditLog.action == AUDIT_ACTION_NO_SHOW,
            ).count(),
            "settlement": s.query(NoShowSettlement).filter(
                NoShowSettlement.booking_id == booking_id
            ).count(),
        }
    finally:
        s.close()


def _status(booking_id: int) -> str:
    s = session()
    try:
        return s.get(Booking, booking_id).status
    finally:
        s.close()


# --------------------------------------------------------------------------
# 1. 时间边界
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "minutes_since_start,expected",
    [
        (-30, OUTCOME_SKIPPED_TOO_EARLY),   # 预约开始前
        (19, OUTCOME_SKIPPED_TOO_EARLY),    # 开始后 19 分钟
        (20, OUTCOME_SKIPPED_TOO_EARLY),    # 恰好 +20min，仍允许签到
        (21, OUTCOME_SETTLED),              # 严格超过 +20min
        (60, OUTCOME_SETTLED),
    ],
)
def test_no_show_time_boundaries(s52_ctx, minutes_since_start, expected):
    b, now, _, _ = _mk_booking(s52_ctx, minutes_since_start=minutes_since_start)
    result = _settle(b.id, now)
    assert result.outcome == expected, result
    assert _status(b.id) == (BOOKING_STATUS_NO_SHOW if expected == OUTCOME_SETTLED
                             else BOOKING_STATUS_PENDING_CHECKIN)


def test_deadline_is_start_plus_20_minutes():
    start = datetime(2026, 12, 10, 10, 0, 0)
    assert no_show_deadline(start) == datetime(2026, 12, 10, 10, 20, 0)


# --------------------------------------------------------------------------
# 2. 状态 / check_in_at 排除与一致性异常
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "status",
    [
        BOOKING_STATUS_PENDING_APPROVAL,
        BOOKING_STATUS_CHECKED_IN,
        BOOKING_STATUS_COMPLETED,
        BOOKING_STATUS_CANCELLED,
        BOOKING_STATUS_REJECTED,
        BOOKING_STATUS_NO_SHOW,
    ],
)
def test_excluded_statuses_never_settled(s52_ctx, status):
    check_in = now_shanghai() - timedelta(minutes=25) if status == BOOKING_STATUS_CHECKED_IN else None
    b, now, _, _ = _mk_booking(s52_ctx, status=status, check_in_at=check_in)
    result = _settle(b.id, now)
    assert result.outcome in (OUTCOME_SKIPPED_STATE, OUTCOME_SKIPPED_CHECKED_IN), result
    assert _status(b.id) == status
    assert _counts(b.id, b.user_id) == {"credit": 0, "audit": 0, "settlement": 0}


def test_pending_checkin_with_check_in_at_is_anomaly_and_skipped(s52_ctx):
    b, now, _, _ = _mk_booking(
        s52_ctx, check_in_at=now_shanghai() - timedelta(minutes=25)
    )
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SKIPPED_INCONSISTENT
    assert _counts(b.id, b.user_id) == {"credit": 0, "audit": 0, "settlement": 0}


def test_checked_in_without_check_in_at_is_anomaly_and_skipped(s52_ctx):
    b, now, _, _ = _mk_booking(s52_ctx, status=BOOKING_STATUS_CHECKED_IN)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SKIPPED_INCONSISTENT
    assert _counts(b.id, b.user_id) == {"credit": 0, "audit": 0, "settlement": 0}


def test_checkin_row_without_check_in_at_is_anomaly_and_skipped(s52_ctx):
    b, now, _, _ = _mk_booking(s52_ctx)
    s = session()
    try:
        s.add(BookingCheckin(
            booking_id=b.id, qr_token="QR_S52T_ANOMALY",
            check_in_at=now - timedelta(minutes=21),
        ))
        s.commit()
    finally:
        s.close()
    assert _settle(b.id, now).outcome == OUTCOME_SKIPPED_INCONSISTENT
    assert _counts(b.id, b.user_id) == {"credit": 0, "audit": 0, "settlement": 0}


# --------------------------------------------------------------------------
# 3. 积分扣分 / 停权 / 流水与审计
# --------------------------------------------------------------------------
def test_score_100_deducts_exactly_20(s52_ctx):
    b, now, _, u = _mk_booking(s52_ctx)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED
    assert (result.before_score, result.deducted, result.after_score) == (100, 20, 80)
    assert _score(u.id).score == 80
    assert _score(u.id).suspended_until is None  # 80 > 50，不触发停权
    s = session()
    try:
        rec = s.query(CreditRecord).filter(CreditRecord.related_booking_id == b.id).one()
        assert rec.type == CREDIT_TYPE_NO_SHOW
        assert rec.change == -20 and rec.balance_after == 80
        assert "100→80" in (rec.reason or "")
        settle = s.query(NoShowSettlement).filter(NoShowSettlement.booking_id == b.id).one()
        assert settle.deducted_score == -20 and settle.suspension_applied is False
        audit = s.query(AuditLog).filter(
            AuditLog.target_id == b.id, AuditLog.action == AUDIT_ACTION_NO_SHOW
        ).one()
        detail = json.loads(audit.detail)
        assert detail["balance_before"] == 100 and detail["balance_after"] == 80
        assert detail["change"] == -20 and detail["suspension_applied"] is False
        bk = s.get(Booking, b.id)
        assert bk.status == BOOKING_STATUS_NO_SHOW and bk.credit_deduction == -20
    finally:
        s.close()
    assert _counts(b.id, b.user_id) == {"credit": 1, "audit": 1, "settlement": 1}


def test_score_10_deducts_only_10_and_triggers_suspension(s52_ctx):
    u = s52_ctx.user("Ulow10", score=10)
    b, now, _, _ = _mk_booking(s52_ctx, user=u)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED
    assert (result.before_score, result.deducted, result.after_score) == (10, 10, 0)
    assert result.suspension_applied is True
    account = _score(u.id)
    assert account.score == 0
    assert account.suspended_until is not None
    assert abs((account.suspended_until - (now + timedelta(days=7))).total_seconds()) < 2
    s = session()
    try:
        rec = s.query(CreditRecord).filter(CreditRecord.related_booking_id == b.id).one()
        assert rec.change == -10 and rec.balance_after == 0
        settle = s.query(NoShowSettlement).filter(NoShowSettlement.booking_id == b.id).one()
        assert settle.deducted_score == -10 and settle.suspension_applied is True
    finally:
        s.close()


def test_score_70_deducts_20_to_50_and_triggers_suspension(s52_ctx):
    """扣分后恰好 50：按 <=50 规则触发 7 天停权。"""
    u = s52_ctx.user("U70", score=70)
    b, now, _, _ = _mk_booking(s52_ctx, user=u)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED
    assert (result.before_score, result.after_score) == (70, 50)
    assert result.suspension_applied is True
    assert _score(u.id).suspended_until is not None


def test_score_71_deducts_20_to_51_no_suspension(s52_ctx):
    """扣分后高于 50：不触发停权。"""
    u = s52_ctx.user("U71", score=71)
    b, now, _, _ = _mk_booking(s52_ctx, user=u)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED
    assert (result.before_score, result.after_score) == (71, 51)
    assert result.suspension_applied is False
    assert _score(u.id).suspended_until is None


def test_existing_active_suspension_is_not_recreated(s52_ctx):
    original_until = now_shanghai() + timedelta(days=3)
    u = s52_ctx.user("Ususp", score=40, suspended_until=original_until)
    b, now, _, _ = _mk_booking(s52_ctx, user=u)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED
    assert result.suspension_applied is False
    assert _score(u.id).suspended_until == original_until


def test_expired_suspension_can_be_reapplied(s52_ctx):
    u = s52_ctx.user("Ususpexp", score=40,
                     suspended_until=now_shanghai() - timedelta(days=1))
    b, now, _, _ = _mk_booking(s52_ctx, user=u)
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED and result.suspension_applied is True


# --------------------------------------------------------------------------
# 4. 幂等 / 并发 / 事务回滚
# --------------------------------------------------------------------------
def test_repeat_scan_is_idempotent(s52_ctx):
    b, now, _, _ = _mk_booking(s52_ctx)
    first = _settle(b.id, now)
    second = _settle(b.id, now)
    assert first.outcome == OUTCOME_SETTLED
    assert second.outcome == OUTCOME_SKIPPED_ALREADY_SETTLED
    assert _counts(b.id, b.user_id) == {"credit": 1, "audit": 1, "settlement": 1}
    assert _score(b.user_id).score == 80


def test_two_workers_settle_only_once(s52_ctx):
    b, now, _, _ = _mk_booking(s52_ctx)
    outcomes: list[str] = []
    barrier = threading.Barrier(2)

    def worker():
        s = session()
        try:
            barrier.wait()
            outcomes.append(settle_no_show(s, b.id, now=now).outcome)
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert outcomes.count(OUTCOME_SETTLED) == 1, outcomes
    assert len(outcomes) == 2
    assert _counts(b.id, b.user_id) == {"credit": 1, "audit": 1, "settlement": 1}
    assert _score(b.user_id).score == 80


def test_mid_transaction_failure_rolls_back_everything(s52_ctx):
    b, now, _, u = _mk_booking(s52_ctx)
    with patch.object(
        no_show_service, "_write_no_show_audit",
        side_effect=RuntimeError("injected failure"),
    ):
        result = _settle(b.id, now)
    assert result.outcome == OUTCOME_ERROR
    assert _status(b.id) == BOOKING_STATUS_PENDING_CHECKIN
    assert _score(u.id).score == 100
    assert _counts(b.id, u.id) == {"credit": 0, "audit": 0, "settlement": 0}
    s = session()
    try:
        assert s.get(Booking, b.id).credit_deduction is None
    finally:
        s.close()


def test_checkin_during_worker_scan_prevents_no_show(s52_ctx):
    """worker 选中候选后、加锁前学生完成签到 → 不得再判 NO_SHOW。"""
    now = now_shanghai()
    start = now - timedelta(minutes=19)  # 仍在签到窗口内
    v = s52_ctx.venue("Vcheckin")
    u = s52_ctx.user("Ucheckin")
    cred = s52_ctx.credential(v.id)
    b = s52_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=start,
        end_at=start + timedelta(minutes=30), status=BOOKING_STATUS_PENDING_CHECKIN,
    )
    controlled_now = start + timedelta(minutes=21)  # worker 视角已超过截止

    original_probe = no_show_service._probe_booking

    def probe_then_student_checks_in(db, booking_id):
        probe = original_probe(db, booking_id)
        # 用另一个独立 Session 模拟学生在 worker 运行期间完成签到。
        s2 = session()
        try:
            user_obj = s2.get(User, u.id)
            checkin_booking(
                s2, user=user_obj, booking_id=booking_id,
                venue_id=v.id, qr_token=cred.token,
            )
        finally:
            s2.close()
        return probe

    with patch.object(no_show_service, "_probe_booking", probe_then_student_checks_in):
        result = _settle(b.id, controlled_now)

    assert result.outcome == OUTCOME_SKIPPED_CHECKED_IN, result
    s = session()
    try:
        bk = s.get(Booking, b.id)
        assert bk.status == BOOKING_STATUS_CHECKED_IN
        assert bk.check_in_at is not None
    finally:
        s.close()
    assert _counts(b.id, u.id) == {"credit": 0, "audit": 0, "settlement": 0}
    assert _score(u.id).score == 100


# --------------------------------------------------------------------------
# 5. 场地时段释放（真实 GET /api/venues/available）
# --------------------------------------------------------------------------
def _available_slots(date_str: str) -> list[tuple[str, str]]:
    resp = client.get(
        "/api/venues/available",
        params={"date": date_str, "capacity_min": 9999, "page": 1, "page_size": 100},
    )
    assert resp.status_code == 200, resp.json()
    items = resp.json()["data"]["items"]
    assert len(items) == 1, items  # capacity_min=9999 只会命中本测试场地
    return [(x["start_at"], x["end_at"]) for x in items[0]["slots"]]


def _covers(slots, start: datetime, end: datetime) -> bool:
    """是否存在与 [start,end) 相交的可用时段（合并后的连续区间）。"""
    ss, ee = start.isoformat(), end.isoformat()
    return any(a < ee and b > ss for a, b in slots)


def test_venue_slot_released_after_no_show(s52_ctx):
    assert BOOKING_STATUS_NO_SHOW not in CONFLICT_BOOKING_STATUSES

    now = now_shanghai()
    target_date = (now + timedelta(days=1)).date()
    day = datetime(target_date.year, target_date.month, target_date.day)
    slot_start = day + timedelta(hours=10)
    slot_end = day + timedelta(hours=11)
    other_start = day + timedelta(hours=12)
    other_end = day + timedelta(hours=13)
    maint_start = day + timedelta(hours=14)
    maint_end = day + timedelta(hours=15)

    v = s52_ctx.venue("Vavail", open_time=time(8), close_time=time(22), capacity=9999)
    u = s52_ctx.user("Uavail")
    b = s52_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=slot_start, end_at=slot_end,
        status=BOOKING_STATUS_PENDING_CHECKIN,
    )
    s52_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=other_start, end_at=other_end,
        status=BOOKING_STATUS_PENDING_CHECKIN,
    )
    s52_ctx.maintenance(v.id, maint_start, maint_end)

    date_str = target_date.isoformat()
    before = _available_slots(date_str)
    # NO_SHOW 前：该时段被有效预约占用。
    assert not _covers(before, slot_start, slot_end), before
    # 其他预约区间与维护窗口均被占用。
    assert not _covers(before, other_start, other_end), before
    assert not _covers(before, maint_start, maint_end), before
    # 开放时间 08:00 之前没有可用时段。
    assert all(a >= (day + timedelta(hours=8)).isoformat() for a, _ in before), before

    # 受控 clock：让这条未来预约从 worker 视角「已超过签到截止」。
    controlled_now = slot_start + timedelta(minutes=21)
    result = _settle(b.id, controlled_now)
    assert result.outcome == OUTCOME_SETTLED, result

    after = _available_slots(date_str)
    # NO_SHOW 后：时段重新可用（合并为连续区间，覆盖 10:00~11:00）。
    assert _covers(after, slot_start, slot_end), after
    # 同场地其他预约区间不受影响、维护窗口继续生效、开放时间边界仍有效。
    assert not _covers(after, other_start, other_end), after
    assert not _covers(after, maint_start, maint_end), after
    assert all(a >= (day + timedelta(hours=8)).isoformat() for a, _ in after), after
    assert all(b <= (day + timedelta(hours=22)).isoformat() for _, b in after), after


# --------------------------------------------------------------------------
# 6. 15 条历史残留：精确隔离（不删除、不改状态）
# --------------------------------------------------------------------------
LEGACY_IDS = set(range(11128, 11143))


def test_legacy_batch_is_isolated_in_local_envs(s52_ctx):
    dev_scope = load_worker_scope("development")
    test_scope = load_worker_scope("test")
    assert set(dev_scope.excluded_booking_ids) == LEGACY_IDS
    assert set(test_scope.excluded_booking_ids) == LEGACY_IDS
    assert dev_scope.min_start_at is not None
    assert "S52T_" in dev_scope.allowed_booking_no_prefixes

    # production 不继承本地排除名单。
    prod_scope = load_worker_scope("production")
    assert prod_scope.excluded_booking_ids == frozenset()
    assert prod_scope.min_start_at is None
    assert prod_scope.allowed_booking_no_prefixes == ()

    now = now_shanghai()
    for env in ("development", "test"):
        cfg = build_worker_config(app_env=env, batch_size=500)
        s = session()
        try:
            ids = find_candidates(s, config=cfg, now=now, limit=500)
        finally:
            s.close()
        assert not (set(ids) & LEGACY_IDS), (env, ids)

        # 即使定向指定 11132，本地环境仍因精确排除名单拒绝。
        targeted = build_worker_config(app_env=env, candidate_booking_ids={11132})
        s = session()
        try:
            assert find_candidates(s, config=targeted, now=now) == []
        finally:
            s.close()

    # production 不加载排除名单：11132 会出现在候选中（只读验证，不结算）。
    prod_cfg = build_worker_config(app_env="production", candidate_booking_ids={11132})
    s = session()
    try:
        assert 11132 in find_candidates(s, config=prod_cfg, now=now)
    finally:
        s.close()


def test_legacy_and_protected_rows_unchanged(s52_ctx):
    s = session()
    try:
        legacy = s.query(Booking).filter(Booking.id.in_(LEGACY_IDS)).all()
        assert len(legacy) == 15
        assert {b.status for b in legacy} == {
            "CANCELLED", "PENDING_CHECKIN", "CHECKED_IN", "COMPLETED",
            "REJECTED", "NO_SHOW",
        }
        assert s.query(CreditRecord).filter(
            CreditRecord.related_booking_id.in_(LEGACY_IDS)
        ).count() == 3
        assert s.query(AuditLog).filter(
            AuditLog.target_type == "booking", AuditLog.target_id.in_(LEGACY_IDS)
        ).count() == 8
        protected = s.query(Booking).filter(Booking.id.in_((10776, 10780, 11675))).all()
        assert {b.id: b.status for b in protected} == {
            10776: "COMPLETED", 10780: "REJECTED", 11675: "PENDING_CHECKIN",
        }
    finally:
        s.close()
