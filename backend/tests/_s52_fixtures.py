"""S5-2 真实 MySQL 测试数据构造器（``S52T_<run_id>`` 独立标识）。

约定：
- 所有场地 / 用户 / 预约 / 凭证 / 维护窗口都带本次运行前缀；
- 预约编号以 ``S52T_`` 开头，与 development/test 的 worker 隔离白名单一致；
- 只按记录 ID 精确清理，不 TRUNCATE、不模糊匹配删除；
- 不触碰 S4-8 的 10776/10780、S5-1 人工预约 11675、15 条 S4-5 历史残留。
"""
from __future__ import annotations

import uuid
from datetime import datetime, time

from app.core.database import get_session_factory
from app.core.jwt_token import create_access_token
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.booking import Booking, BookingCheckin
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_qr_credential import VenueQrCredential

def session():
    return get_session_factory()()


class S52Context:
    """按 ID 跟踪并及时回收本模块创建的全部记录。

    ``prefix`` 允许 S5-3 等后续阶段复用本构造器并以独立标识（如 ``S53T_``）
    隔离测试数据，避免与 S5-2 的 ``S52T_`` 白名单混淆。默认保持 ``S52T_``。
    """

    def __init__(self, *, prefix: str | None = None) -> None:
        self.prefix = prefix or (
            "S52T_" + datetime.now().strftime("%m%d%H%M%S") + "_" + uuid.uuid4().hex[:5] + "_"
        )
        self.venue_ids: list[int] = []
        self.user_ids: list[int] = []
        self.booking_ids: list[int] = []
        self.credential_ids: list[int] = []
        self.hours_ids: list[int] = []
        self.maintenance_ids: list[int] = []
        self.tokens: dict[str, str] = {}

    # ---- 构造器 ----
    def venue(
        self,
        suffix: str,
        *,
        open_time: time = time(0, 0),
        close_time: time = time(23, 59),
        capacity: int = 10,
    ) -> Venue:
        s = session()
        try:
            v = Venue(
                name=f"{self.prefix}{suffix}", status="ENABLED",
                capacity=capacity, location="S5-2 测试场地",
                # 阶段七：空档查询仅返回 PUBLISHED 场地，测试场地须显式发布，
                # 否则 /api/venues/available 会把它过滤掉。
                publication_status="PUBLISHED",
            )
            s.add(v)
            s.flush()
            h = VenueHours(
                venue_id=v.id, weekday=None,
                open_time=open_time, close_time=close_time,
            )
            s.add(h)
            s.flush()
            s.commit()
            self.venue_ids.append(v.id)
            self.hours_ids.append(h.id)
            return s.query(Venue).filter(Venue.id == v.id).one()
        finally:
            s.close()

    def maintenance(self, venue_id: int, start_at: datetime, end_at: datetime) -> int:
        s = session()
        try:
            m = VenueMaintenance(
                venue_id=venue_id, start_at=start_at, end_at=end_at,
                reason="S5-2 availability 验证",
            )
            s.add(m)
            s.commit()
            self.maintenance_ids.append(m.id)
            return m.id
        finally:
            s.close()

    def user(
        self,
        suffix: str,
        *,
        score: int = 100,
        suspended_until: datetime | None = None,
    ) -> User:
        s = session()
        try:
            u = User(
                student_no=f"{self.prefix}{suffix}",
                name=f"S5-2 测试用户{suffix}",
                password_hash=hash_password("S52test!pass"),
                is_active=True,
            )
            s.add(u)
            s.flush()
            s.add(UserRole(user_id=u.id, role="STUDENT"))
            s.add(CreditAccount(
                user_id=u.id, score=score, suspended_until=suspended_until,
            ))
            token, _ = create_access_token(u.id)
            s.commit()
            self.user_ids.append(u.id)
            self.tokens[suffix] = token
            return s.query(User).filter(User.id == u.id).one()
        finally:
            s.close()

    def booking(
        self,
        *,
        venue_id: int,
        user_id: int,
        start_at: datetime,
        end_at: datetime,
        status: str,
        check_in_at: datetime | None = None,
    ) -> Booking:
        s = session()
        try:
            b = Booking(
                booking_no=self.prefix + "b" + uuid.uuid4().hex[:8],
                venue_id=venue_id,
                user_id=user_id,
                start_at=start_at,
                end_at=end_at,
                status=status,
                check_in_at=check_in_at,
            )
            s.add(b)
            s.commit()
            self.booking_ids.append(b.id)
            return s.query(Booking).filter(Booking.id == b.id).one()
        finally:
            s.close()

    def credential(self, venue_id: int, *, mode: str = "production") -> VenueQrCredential:
        s = session()
        try:
            c = VenueQrCredential(
                venue_id=venue_id,
                token="QR" + uuid.uuid4().hex[:40],
                mode=mode,
                issuance="seed_tool",
                is_active=True,
                expires_at=None,
            )
            s.add(c)
            s.commit()
            self.credential_ids.append(c.id)
            return s.query(VenueQrCredential).filter(VenueQrCredential.id == c.id).one()
        finally:
            s.close()

    def set_booking_fields(self, booking_id: int, **fields) -> None:
        s = session()
        try:
            b = s.get(Booking, booking_id)
            for key, value in fields.items():
                setattr(b, key, value)
            s.commit()
        finally:
            s.close()

    def set_score(self, user_id: int, *, score: int, suspended_until=None) -> None:
        s = session()
        try:
            a = s.query(CreditAccount).filter(CreditAccount.user_id == user_id).one()
            a.score = score
            a.suspended_until = suspended_until
            s.commit()
        finally:
            s.close()

    # ---- 精确清理 ----
    def cleanup(self) -> None:
        s = session()
        try:
            if self.booking_ids:
                s.query(NoShowSettlement).filter(
                    NoShowSettlement.booking_id.in_(self.booking_ids)
                ).delete(synchronize_session=False)
                s.query(CreditRecord).filter(
                    CreditRecord.related_booking_id.in_(self.booking_ids)
                ).delete(synchronize_session=False)
                s.query(BookingCheckin).filter(
                    BookingCheckin.booking_id.in_(self.booking_ids)
                ).delete(synchronize_session=False)
                s.query(AuditLog).filter(
                    AuditLog.target_type == "booking",
                    AuditLog.target_id.in_(self.booking_ids),
                ).delete(synchronize_session=False)
            if self.credential_ids:
                s.query(VenueQrCredential).filter(
                    VenueQrCredential.id.in_(self.credential_ids)
                ).delete(synchronize_session=False)
            if self.maintenance_ids:
                s.query(VenueMaintenance).filter(
                    VenueMaintenance.id.in_(self.maintenance_ids)
                ).delete(synchronize_session=False)
            if self.booking_ids:
                s.query(Booking).filter(Booking.id.in_(self.booking_ids)).delete(
                    synchronize_session=False
                )
            if self.user_ids:
                s.query(CreditRecord).filter(
                    CreditRecord.user_id.in_(self.user_ids)
                ).delete(synchronize_session=False)
                s.query(CreditAccount).filter(
                    CreditAccount.user_id.in_(self.user_ids)
                ).delete(synchronize_session=False)
                s.query(UserRole).filter(UserRole.user_id.in_(self.user_ids)).delete(
                    synchronize_session=False
                )
            if self.hours_ids:
                s.query(VenueHours).filter(VenueHours.id.in_(self.hours_ids)).delete(
                    synchronize_session=False
                )
            for vid in self.venue_ids:
                v = s.get(Venue, vid)
                if v is not None:
                    s.delete(v)
            for uid in self.user_ids:
                u = s.get(User, uid)
                if u is not None:
                    s.delete(u)
            s.commit()
        finally:
            s.close()
