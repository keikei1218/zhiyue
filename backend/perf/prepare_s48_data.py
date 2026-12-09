"""S4-8 联调数据准备：仅构造无法通过真实流程创建的测试数据。

- 测试学生用户（S48T 前缀，2 个，用于审批流程隔离）；
- CHECKED_IN 测试预约（TEST FIXTURE，本阶段无二维码签到，直接构造）。

普通/特殊预约在联调脚本中通过真实 HTTP 创建，此处不构造。
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, ".")

from app.core.security import hash_password  # noqa: E402
from app.core.time_utils import now_shanghai  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.models.booking import Booking  # noqa: E402
from app.models.credit import CreditAccount  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.user_role import UserRole  # noqa: E402

RUN_ID = os.environ.get("S48_RUN_ID") or ("S48T" + datetime.now().strftime("%m%d%H%M%S"))
TEST_PASSWORD = "S48Test!pass"
VENUE_SPECIAL = 56  # S42_PERF_003，college 1，有 SPECIAL_EQUIPMENT(PROFESSIONAL_AUDIO) 规则


def _db():
    return get_session_factory()()


def create_student(suffix: str) -> dict:
    s = _db()
    pwd = hash_password(TEST_PASSWORD)
    try:
        u = User(
            student_no=f"{RUN_ID}{suffix}",
            name=f"S48联调{suffix}",
            password_hash=pwd,
            is_active=True,
        )
        s.add(u)
        s.flush()
        s.add(UserRole(user_id=u.id, role="STUDENT"))
        s.add(CreditAccount(user_id=u.id, score=100))
        s.commit()
        return {"id": u.id, "student_no": f"{RUN_ID}{suffix}"}
    finally:
        s.close()


def create_checked_in_booking(user_id: int, venue_id: int) -> dict:
    """直接构造 CHECKED_IN 预约（TEST FIXTURE — NOT A REAL QR CHECK-IN）。"""
    s = _db()
    try:
        past = now_shanghai() - timedelta(hours=1)
        b = Booking(
            booking_no=f"S48T{datetime.now().strftime('%H%M%S%f')}",
            venue_id=venue_id,
            user_id=user_id,
            start_at=past - timedelta(minutes=30),
            end_at=past + timedelta(minutes=30),
            status="CHECKED_IN",
            check_in_at=past,
        )
        s.add(b)
        s.flush()
        booking_id = b.id
        s.commit()
        return {"id": booking_id, "booking_no": b.booking_no, "status": "CHECKED_IN"}
    finally:
        s.close()


def main():
    print(f"RUN_ID={RUN_ID}")
    result = {"run_id": RUN_ID, "venue_special": VENUE_SPECIAL, "test_password": TEST_PASSWORD}

    stu_a = create_student("STU01")
    stu_b = create_student("STU02")
    result["students"] = {"stu_a": stu_a, "stu_b": stu_b}

    checked_in = create_checked_in_booking(stu_a["id"], VENUE_SPECIAL)
    result["checked_in_booking"] = checked_in

    out = f"perf/s48_data_{RUN_ID}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"数据清单已写入 {out}")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
