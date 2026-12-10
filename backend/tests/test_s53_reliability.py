"""S5-3：调度与幂等/并发可靠性（真实 MySQL）。

这是阶段五第三子阶段的补充测试，聚焦 S5-2 已实现能力中 S5-3 明确要求、
但此前未显式覆盖的**签到与 NO_SHOW 竞争**双向场景，以及真实多线程并发下
「最终只有一个合法结果」的断言。

数据约定：
- 使用 ``S53T_<run_id>`` 独立标识（复用 S52Context 构造器，仅改前缀）；
- 只按 ID 精确清理，不 TRUNCATE / 不模糊删除；
- 不触碰 11128—11142、10776/10780、11675 等历史与保护数据。

覆盖：
1. NO_SHOW 先获得锁结算成功后，学生再签到必须被拒绝（反向竞争）；
2. 签到与 NO_SHOW 两个线程同时竞争，最终只有一个合法结果；
3. 恰好 +20min 边界不被结算，>+20min 才结算（与 S5-2 边界一致，回归确认）；
4. 已结算预约重启（再次 settle + 再次扫描）不重复扣分 / 流水 / 结算 / 审计。
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from app.models.booking import Booking, BookingCheckin
from app.models.booking_status import (
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_PENDING_CHECKIN,
)
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.services import no_show_service
from app.services.booking_service import checkin_booking
from app.services.no_show_service import (
    OUTCOME_SETTLED,
    OUTCOME_SKIPPED_ALREADY_SETTLED,
    OUTCOME_SKIPPED_TOO_EARLY,
    settle_no_show,
)
from tests._s52_fixtures import S52Context, session


@pytest.fixture(scope="module")
def s53_ctx():
    ctx = S52Context(prefix="S53T_")
    try:
        yield ctx
    finally:
        ctx.cleanup()


def _counts(booking_id: int, user_id: int) -> dict[str, int]:
    s = session()
    try:
        return {
            "settlement": s.query(NoShowSettlement)
            .filter(NoShowSettlement.booking_id == booking_id).count(),
            "credit": s.query(CreditRecord)
            .filter(CreditRecord.related_booking_id == booking_id).count(),
            "checkin": s.query(BookingCheckin)
            .filter(BookingCheckin.booking_id == booking_id).count(),
            "no_show_credit": s.query(CreditRecord)
            .filter(CreditRecord.related_booking_id == booking_id,
                    CreditRecord.type == "NO_SHOW").count(),
        }
    finally:
        s.close()


def _score(user_id: int) -> int:
    s = session()
    try:
        a = s.query(CreditAccount).filter(CreditAccount.user_id == user_id).one()
        return int(a.score)
    finally:
        s.close()


def _status(booking_id: int) -> str:
    s = session()
    try:
        return s.get(Booking, booking_id).status
    finally:
        s.close()


# --------------------------------------------------------------------------
# 1. NO_SHOW 先结算成功后，学生签到必须被拒绝（反向竞争）
# --------------------------------------------------------------------------
def test_no_show_first_then_checkin_is_rejected(s53_ctx):
    """worker 先结算为 NO_SHOW 后，学生签到返回 400，不产生重复流水/结算/审计。"""
    now = now_stamp()
    start = now - timedelta(minutes=21)  # 已严格超过 +20min
    v = s53_ctx.venue("VnoFirst")
    u = s53_ctx.user("UnoFirst")
    cred = s53_ctx.credential(v.id)
    b = s53_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=start,
        end_at=start + timedelta(minutes=30), status=BOOKING_STATUS_PENDING_CHECKIN,
    )

    # worker 先结算。
    result = _settle(b.id, now)
    assert result.outcome == OUTCOME_SETTLED, result
    assert _status(b.id) == BOOKING_STATUS_NO_SHOW

    # 学生随后尝试签到。把签到时间冻结在「窗口内」的 +10min，从而证明被拒
    # 是**因为状态已 NO_SHOW**，而不是因为时间已过期。
    with patch("app.services.booking_service.now_shanghai", return_value=start + timedelta(minutes=10)):
        with pytest.raises(Exception) as exc:
            _do_checkin(b.id, v.id, cred.token, u.id)
    # checkin_booking 对非 PENDING_CHECKIN 状态抛 ApiError（STATE_INVALID）。
    assert "STATE_INVALID" in str(exc.value) or "状态" in str(exc.value)

    # 仍保持 NO_SHOW，且只有一次结算/流水，无签到记录。
    assert _status(b.id) == BOOKING_STATUS_NO_SHOW
    c = _counts(b.id, u.id)
    assert c["settlement"] == 1
    assert c["no_show_credit"] == 1
    assert c["checkin"] == 0
    assert _score(u.id) == 80


# --------------------------------------------------------------------------
# 2. 签到与 NO_SHOW 同时竞争：最终只有一个合法结果
# --------------------------------------------------------------------------
def test_checkin_vs_no_show_race_single_outcome(s53_ctx):
    """两个线程同时执行签到与结算，最终只能是 CHECKED_IN 或 NO_SHOW 之一。"""
    now = now_stamp()
    start = now - timedelta(minutes=21)
    v = s53_ctx.venue("Vrace")
    u = s53_ctx.user("Urace")
    cred = s53_ctx.credential(v.id)
    b = s53_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=start,
        end_at=start + timedelta(minutes=30), status=BOOKING_STATUS_PENDING_CHECKIN,
    )

    results: list[str] = []
    barrier = threading.Barrier(2)

    def do_no_show():
        barrier.wait()
        results.append(("no_show", _settle(b.id, now).outcome))

    def do_checkin():
        barrier.wait()
        try:
            _do_checkin(b.id, v.id, cred.token, u.id)
            results.append(("checkin", "OK"))
        except Exception as exc:  # noqa: BLE001 - 竞争失败是预期之一
            results.append(("checkin", type(exc).__name__))

    threads = [
        threading.Thread(target=do_no_show),
        threading.Thread(target=do_checkin),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    final_status = _status(b.id)
    assert final_status in (BOOKING_STATUS_CHECKED_IN, BOOKING_STATUS_NO_SHOW), final_status

    # 依据最终状态断言一致性：绝不出现「既签到又扣分」。
    c = _counts(b.id, u.id)
    if final_status == BOOKING_STATUS_CHECKED_IN:
        assert c["checkin"] == 1
        assert c["no_show_credit"] == 0
        assert c["settlement"] == 0
        assert _score(u.id) == 100
    else:  # NO_SHOW
        assert c["settlement"] == 1
        assert c["no_show_credit"] == 1
        assert c["checkin"] == 0
        assert _score(u.id) == 80


# --------------------------------------------------------------------------
# 3. 时间边界（与 S5-2 规则一致，回归确认）
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "minutes_since_start,expected",
    [
        (19, OUTCOME_SKIPPED_TOO_EARLY),
        (20, OUTCOME_SKIPPED_TOO_EARLY),  # 恰好 +20min 仍不算爽约
        (21, OUTCOME_SETTLED),
    ],
)
def test_no_show_boundary_at_20_minutes(s53_ctx, minutes_since_start, expected):
    now = now_stamp()
    start = now - timedelta(minutes=minutes_since_start)
    v = s53_ctx.venue(f"Vb{minutes_since_start}")
    u = s53_ctx.user(f"Ub{minutes_since_start}")
    b = s53_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=start,
        end_at=start + timedelta(minutes=30), status=BOOKING_STATUS_PENDING_CHECKIN,
    )
    result = _settle(b.id, now)
    assert result.outcome == expected, result
    if expected == OUTCOME_SETTLED:
        assert _score(u.id) == 80
    else:
        assert _score(u.id) == 100


# --------------------------------------------------------------------------
# 4. 已结算预约重启不重复结算（幂等，真实 MySQL）
# --------------------------------------------------------------------------
def test_restart_does_not_double_settle(s53_ctx):
    now = now_stamp()
    start = now - timedelta(minutes=30)
    v = s53_ctx.venue("Vrestart")
    u = s53_ctx.user("Urestart")
    b = s53_ctx.booking(
        venue_id=v.id, user_id=u.id, start_at=start,
        end_at=start + timedelta(minutes=30), status=BOOKING_STATUS_PENDING_CHECKIN,
    )

    first = _settle(b.id, now)
    assert first.outcome == OUTCOME_SETTLED

    # 模拟 worker 重启后再次扫描同一条预约：应跳过。
    second = _settle(b.id, now)
    assert second.outcome == OUTCOME_SKIPPED_ALREADY_SETTLED

    c = _counts(b.id, u.id)
    assert c["settlement"] == 1
    assert c["no_show_credit"] == 1
    assert _score(u.id) == 80


# --------------------------------------------------------------------------
# 辅助
# --------------------------------------------------------------------------
def now_stamp() -> datetime:
    from app.core.time_utils import now_shanghai
    return now_shanghai()


def _settle(booking_id: int, now: datetime):
    s = session()
    try:
        return settle_no_show(s, booking_id, now=now)
    finally:
        s.close()


def _do_checkin(booking_id: int, venue_id: int, qr_token: str, user_id: int):
    s = session()
    try:
        from app.models.user import User
        user = s.get(User, user_id)
        checkin_booking(
            s, user=user, booking_id=booking_id,
            venue_id=venue_id, qr_token=qr_token,
        )
    finally:
        s.close()
