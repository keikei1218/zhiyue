"""S6 真实 MySQL 测试数据构造器（``S6T_<run_id>`` 独立标识）。

复用 S5-2 的 ``S52Context`` 构造器（以 ``S6T_`` 前缀隔离），并扩展：
- ``settlement``：直接构造 NoShowSettlement（用于申诉测试，绕过 worker 时序）；
- ``appeal``：构造申诉记录；
- 精确回收 appeal / settlement 及关联流水，不 TRUNCATE、不模糊删除。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from app.core.database import get_session_factory
from app.models.audit_log import AuditLog
from app.models.appeal import Appeal
from app.models.credit import CreditRecord
from app.models.no_show import NoShowSettlement
from tests._s52_fixtures import S52Context


def session():
    return get_session_factory()()


class S6Context(S52Context):
    """S6 测试上下文：在 S52Context 基础上补充申诉/结算构造与清理。"""

    def __init__(self) -> None:
        # 前缀需足够短：student_no 列为 String(32)，前缀 + 后缀不得超过 32。
        super().__init__(prefix="S6T_" + uuid.uuid4().hex[:6] + "_")
        self.appeal_ids: list[int] = []
        self.settlement_ids: list[int] = []

    def settlement(self, *, booking_id: int, user_id: int, deducted_score: int = -20, suspension_applied: bool = False) -> NoShowSettlement:
        """构造爽约结算记录（deducted_score 存负值，与 no_show_service 一致）。"""
        s = session()
        try:
            st = NoShowSettlement(
                booking_id=booking_id,
                user_id=user_id,
                deducted_score=deducted_score,
                suspension_applied=suspension_applied,
                settled_at=datetime.now(),
            )
            s.add(st)
            s.commit()
            self.settlement_ids.append(st.id)
            return s.query(NoShowSettlement).filter(NoShowSettlement.id == st.id).one()
        finally:
            s.close()

    def appeal(self, *, booking_id: int, user_id: int, reason: str, status: str = "PENDING") -> Appeal:
        """构造申诉记录（默认 PENDING）。"""
        s = session()
        try:
            a = Appeal(booking_id=booking_id, user_id=user_id, reason=reason, status=status)
            s.add(a)
            s.commit()
            self.appeal_ids.append(a.id)
            return s.query(Appeal).filter(Appeal.id == a.id).one()
        finally:
            s.close()

    def cleanup(self) -> None:
        """精确回收 S6 新增记录（先 appeal/settlement，再走父类清理）。"""
        s = session()
        try:
            if self.appeal_ids:
                s.query(AuditLog).filter(
                    AuditLog.target_type == "appeal",
                    AuditLog.target_id.in_(self.appeal_ids),
                ).delete(synchronize_session=False)
                s.query(Appeal).filter(Appeal.id.in_(self.appeal_ids)).delete(synchronize_session=False)
            if self.settlement_ids:
                s.query(NoShowSettlement).filter(NoShowSettlement.id.in_(self.settlement_ids)).delete(synchronize_session=False)
            if self.booking_ids:
                s.query(CreditRecord).filter(
                    CreditRecord.related_booking_id.in_(self.booking_ids)
                ).delete(synchronize_session=False)
            s.commit()
        finally:
            s.close()
        super().cleanup()
