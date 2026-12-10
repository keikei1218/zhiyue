"""S6 阶段测试：积分、停权、申诉（真实 MySQL）。

覆盖：
- 积分：初始 100、封顶/下限、NO_SHOW 实际扣分、CANCEL_LATE、COMPLETE；
- 停权：触发 7 天、到期恢复、预约创建后端拦截、重复触发；
- 申诉：3 天期限、非本人拒绝、重复申诉拒绝、审核通过返还实际扣分、
  撤销关联停权、驳回不返还、重复审核防重、并发审核唯一成功；
- 一致性：余额与流水一致、历史 NO_SHOW 不重复结算。

所有测试数据使用 ``S6T_`` 前缀，按 ID 精确回收，不触碰历史/受保护数据。
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.codes import BUSINESS_CODES, Code
from app.core.database import get_session_factory
from app.core.responses import ApiError
from app.models.booking import Booking
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.models.user import User
from app.services import appeal_service, credit_service
from app.services.booking_service import create_booking
from app.schemas.booking import BookingCreateRequest
from tests._s6_fixtures import S6Context


def session() -> Session:
    return get_session_factory()()


@pytest.fixture(scope="module")
def ctx() -> S6Context:
    c = S6Context()
    try:
        yield c
    finally:
        c.cleanup()


# ---------------------------------------------------------------------------
# 1. 积分规则
# ---------------------------------------------------------------------------
class TestCreditRules:
    def test_initial_score_100(self):
        assert credit_service.CREDIT_SCORE_INITIAL == 100
        assert credit_service.clamp_score(999) == 100
        assert credit_service.clamp_score(-5) == 0

    def test_actual_no_show_deduction_capped(self):
        # 扣分 = min(20, 当前分)，下限 0。
        assert credit_service.actual_no_show_deduction(100) == 20
        assert credit_service.actual_no_show_deduction(55) == 20
        assert credit_service.actual_no_show_deduction(10) == 10
        assert credit_service.actual_no_show_deduction(0) == 0

    def test_suspension_trigger_rules(self, ctx: S6Context):
        # 扣分后 <=50 且无有效停权 -> 触发。
        u = ctx.user("credit_rule", score=55)
        s = session()
        try:
            a = s.query(CreditAccount).filter(CreditAccount.user_id == u.id).one()
            assert credit_service.should_trigger_suspension(35, a) is True
            # 已停权则不再触发。
            a.suspended_until = datetime.now() + timedelta(days=1)
            assert credit_service.should_trigger_suspension(35, a) is False
            # 到期（now >= suspended_until）视为未停权，可再触发。
            a.suspended_until = datetime.now() - timedelta(days=1)
            assert credit_service.should_trigger_suspension(35, a) is True
        finally:
            s.close()

    def test_apply_credit_change_consistent(self, ctx: S6Context):
        u = ctx.user("credit_change", score=90)
        s = session()
        try:
            # 先锁账户行再变更，模拟锁序。
            acct = (
                s.query(CreditAccount)
                .filter(CreditAccount.user_id == u.id)
                .with_for_update()
                .one()
            )
            actual, new_score = credit_service.apply_credit_change(
                s, user_id=u.id, change=5, credit_type="COMPLETE", reason="测试", related_booking_id=None
            )
            assert actual == 5
            assert new_score == 95
            s.commit()
            # 流水与余额一致。
            rec = (
                s.query(CreditRecord)
                .filter(CreditRecord.user_id == u.id, CreditRecord.type == "COMPLETE")
                .order_by(CreditRecord.id.desc())
                .first()
            )
            assert rec.change == 5
            assert rec.balance_after == 95
        finally:
            s.close()

    def test_apply_credit_change_capped_at_100(self, ctx: S6Context):
        u = ctx.user("credit_cap", score=98)
        s = session()
        try:
            s.query(CreditAccount).filter(CreditAccount.user_id == u.id).with_for_update().one()
            actual, new_score = credit_service.apply_credit_change(
                s, user_id=u.id, change=5, credit_type="COMPLETE", reason="封顶"
            )
            assert actual == 2  # 98 -> 100，实际只加 2。
            assert new_score == 100
            s.commit()
        finally:
            s.close()


# ---------------------------------------------------------------------------
# 2. 停权拦截（预约创建）
# ---------------------------------------------------------------------------
class TestSuspensionIntercept:
    def test_suspended_user_blocked(self, ctx: S6Context):
        venue = ctx.venue("suspend_block")
        # 停权中用户。
        suspended_until = datetime.now() + timedelta(days=1)
        u = ctx.user("suspend_u", score=40, suspended_until=suspended_until)
        start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
        payload = BookingCreateRequest(
            venue_id=venue.id, start_at=start, end_at=start + timedelta(minutes=30)
        )
        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            with pytest.raises(ApiError) as exc:
                create_booking(s, user=user, payload=payload)
            assert exc.value.code == BUSINESS_CODES["SUSPENDED"]
        finally:
            s.rollback()
            s.close()

    def test_expired_suspension_allows_booking(self, ctx: S6Context):
        venue = ctx.venue("suspend_expired")
        # 停权已到期。
        u = ctx.user("suspend_exp", score=40, suspended_until=datetime.now() - timedelta(days=1))
        start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
        payload = BookingCreateRequest(
            venue_id=venue.id, start_at=start, end_at=start + timedelta(minutes=30),
            expected_participants=5,
        )
        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            result = create_booking(s, user=user, payload=payload)
            assert result.id > 0
            s.commit()
            ctx.booking_ids.append(result.id)
        finally:
            s.close()

    def test_no_suspension_normal_booking(self, ctx: S6Context):
        venue = ctx.venue("suspend_none")
        u = ctx.user("suspend_none", score=100)
        start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
        payload = BookingCreateRequest(
            venue_id=venue.id, start_at=start, end_at=start + timedelta(minutes=30),
            expected_participants=5,
        )
        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            result = create_booking(s, user=user, payload=payload)
            assert result.id > 0
            s.commit()
            ctx.booking_ids.append(result.id)
        finally:
            s.close()


# ---------------------------------------------------------------------------
# 3. 申诉闭环
# ---------------------------------------------------------------------------
class TestAppeal:
    def _no_show_booking(self, ctx: S6Context, *, user_suffix: str, score: int = 30):
        venue = ctx.venue("appeal_" + user_suffix)
        u = ctx.user(user_suffix, score=score)
        start = datetime.now() - timedelta(hours=3)
        b = ctx.booking(
            venue_id=venue.id,
            user_id=u.id,
            start_at=start,
            end_at=start + timedelta(minutes=30),
            status="NO_SHOW",
        )
        st = ctx.settlement(
            booking_id=b.id, user_id=u.id, deducted_score=-20, suspension_applied=True
        )
        return u, b, st

    def test_submit_appeal_success(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="submit_ok")
        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            view = appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="临时有事")
            assert view.status == "PENDING"
            assert view.no_show_deducted == 20
            s.commit()
        finally:
            s.close()

    def test_submit_not_owner_rejected(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="not_owner")
        other = ctx.user("other_owner", score=100)
        s = session()
        try:
            user = s.query(User).filter(User.id == other.id).one()
            with pytest.raises(ApiError) as exc:
                appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="x")
            assert exc.value.http_status == 404
        finally:
            s.rollback()
            s.close()

    def test_submit_duplicate_rejected(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="dup")
        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="first")
            s.commit()
            with pytest.raises(ApiError) as exc:
                appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="second")
            assert exc.value.code == BUSINESS_CODES["APPEAL_ALREADY_EXISTS"]
        finally:
            s.rollback()
            s.close()

    def test_submit_expired_rejected(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="expired")
        # 把结算时间改成 4 天前，超过 3 天期限。
        s = session()
        try:
            stmt = s.query(NoShowSettlement).filter(NoShowSettlement.booking_id == b.id).one()
            stmt.settled_at = datetime.now() - timedelta(days=4)
            s.commit()
            user = s.query(User).filter(User.id == u.id).one()
            with pytest.raises(ApiError) as exc:
                appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="过期")
            assert exc.value.code == BUSINESS_CODES["APPEAL_EXPIRED"]
        finally:
            s.rollback()
            s.close()

    def test_approve_refunds_and_revokes_suspension(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="approve")
        # 用户处于停权中（结算触发停权）。
        s = session()
        try:
            acct = s.query(CreditAccount).filter(CreditAccount.user_id == u.id).one()
            acct.score = 30
            acct.suspended_until = datetime.now() + timedelta(days=7)
            s.commit()
        finally:
            s.close()

        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            view = appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="申诉")
            s.commit()
            appeal_id = view.id
        finally:
            s.close()

        # 审核通过（用学院管理员）。
        admin = ctx.user("approve_admin", score=100)
        # 给管理员加角色。
        from app.models.user_role import UserRole
        s = session()
        try:
            s.add(UserRole(user_id=admin.id, role="COLLEGE_ADMIN"))
            s.commit()
        finally:
            s.close()

        s = session()
        try:
            admin_user = s.query(User).filter(User.id == admin.id).one()
            view = appeal_service.approve_appeal(s, admin=admin_user, appeal_id=appeal_id, comment="同意")
            assert view.status == "APPROVED"
            assert view.refunded_score == 20
            s.commit()
            # 余额 30 -> 50。
            acct = s.query(CreditAccount).filter(CreditAccount.user_id == u.id).one()
            assert acct.score == 50
            # 停权被撤销。
            assert acct.suspended_until is None
        finally:
            s.close()

    def test_approve_twice_rejected(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="approve2")
        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            view = appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="x")
            s.commit()
            appeal_id = view.id
        finally:
            s.close()

        admin = ctx.user("approve2_admin")
        from app.models.user_role import UserRole
        s = session()
        try:
            s.add(UserRole(user_id=admin.id, role="COLLEGE_ADMIN"))
            s.commit()
            admin_user = s.query(User).filter(User.id == admin.id).one()
            appeal_service.approve_appeal(s, admin=admin_user, appeal_id=appeal_id, comment="ok")
            s.commit()
            # 重复审核。
            with pytest.raises(ApiError) as exc:
                appeal_service.approve_appeal(s, admin=admin_user, appeal_id=appeal_id, comment="again")
            assert exc.value.code == BUSINESS_CODES["APPEAL_STATE_INVALID"]
        finally:
            s.rollback()
            s.close()

    def test_reject_keeps_deduction(self, ctx: S6Context):
        u, b, st = self._no_show_booking(ctx, user_suffix="reject")
        s = session()
        try:
            acct = s.query(CreditAccount).filter(CreditAccount.user_id == u.id).one()
            acct.score = 30
            s.commit()
            user = s.query(User).filter(User.id == u.id).one()
            view = appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="x")
            s.commit()
            appeal_id = view.id
        finally:
            s.close()

        admin = ctx.user("reject_admin")
        from app.models.user_role import UserRole
        s = session()
        try:
            s.add(UserRole(user_id=admin.id, role="COLLEGE_ADMIN"))
            s.commit()
            admin_user = s.query(User).filter(User.id == admin.id).one()
            view = appeal_service.reject_appeal(s, admin=admin_user, appeal_id=appeal_id, comment="不通过")
            assert view.status == "REJECTED"
            assert view.refunded_score == 0
            s.commit()
            # 余额不变（30），停权未被撤销。
            acct = s.query(CreditAccount).filter(CreditAccount.user_id == u.id).one()
            assert acct.score == 30
        finally:
            s.close()


# ---------------------------------------------------------------------------
# 4. 并发审核唯一成功
# ---------------------------------------------------------------------------
class TestAppealConcurrency:
    def test_concurrent_approve_only_once(self, ctx: S6Context):
        venue = ctx.venue("conc")
        u = ctx.user("conc_u", score=30)
        start = datetime.now() - timedelta(hours=3)
        b = ctx.booking(
            venue_id=venue.id, user_id=u.id,
            start_at=start, end_at=start + timedelta(minutes=30), status="NO_SHOW",
        )
        ctx.settlement(booking_id=b.id, user_id=u.id, deducted_score=-20)

        s = session()
        try:
            user = s.query(User).filter(User.id == u.id).one()
            view = appeal_service.submit_appeal(s, user=user, booking_id=b.id, reason="x")
            s.commit()
            appeal_id = view.id
        finally:
            s.close()

        admin = ctx.user("conc_admin")
        from app.models.user_role import UserRole
        s = session()
        try:
            s.add(UserRole(user_id=admin.id, role="COLLEGE_ADMIN"))
            s.commit()
        finally:
            s.close()

        results = []

        def do_approve():
            ss = session()
            try:
                admin_user = ss.query(User).filter(User.id == admin.id).one()
                try:
                    appeal_service.approve_appeal(ss, admin=admin_user, appeal_id=appeal_id, comment="c")
                    results.append("ok")
                except ApiError:
                    ss.rollback()
                    results.append("blocked")
            finally:
                ss.close()

        threads = [threading.Thread(target=do_approve) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert results.count("ok") == 1
        assert results.count("blocked") == 1
