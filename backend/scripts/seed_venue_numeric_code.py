"""场地数字码签发工具（签到双通道：数字码备用入口）。

用途：为指定场地生成「数字码」签到凭证，供扫码无法使用时完成真实签到。
数字码由场地管理员签发并告知预约人（例如张贴在场地方 / 由管理员口述）。

安全约束：
- 数字码仅由本工具 / 管理端签发，**不硬编码固定万能码**；
- 数字码使用 secrets 生成 6 位随机数字（不可预测、非连续）；
- 支持有效期（--hours）与错误次数限制（--max-attempts）；
- 数字码一次性消费（used_at 非空即已使用，不可重复签到）；
- 不输出数据库密码、JWT Secret、账号口令或用户 Token；
- 生成的数字码会打印到终端，不写入 Git 忽略文件之外的地方。

用法（在 backend 目录下）：
    .venv/Scripts/python.exe scripts/seed_venue_numeric_code.py --venue-id 1 --hours 24
    .venv/Scripts/python.exe scripts/seed_venue_numeric_code.py --venue-id 1 --max-attempts 5
    .venv/Scripts/python.exe scripts/seed_venue_numeric_code.py --list --venue-id 1
    .venv/Scripts/python.exe scripts/seed_venue_numeric_code.py --revoke --code 123456
"""
from __future__ import annotations

import argparse
import secrets
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.database import get_session_factory  # noqa: E402
from app.core.time_utils import now_shanghai  # noqa: E402
from app.models.venue import Venue  # noqa: E402
from app.models.venue_numeric_code import VenueNumericCode  # noqa: E402

# 数字码位数。
NUMERIC_CODE_DIGITS = 6


def _gen_code() -> str:
    """生成 6 位随机数字码（不可预测，允许前导 0，保证固定位数）。"""
    value = secrets.randbelow(10 ** NUMERIC_CODE_DIGITS)
    return str(value).zfill(NUMERIC_CODE_DIGITS)


def create_numeric_code(
    session: Session,
    venue_id: int,
    hours: int | None,
    max_attempts: int | None,
) -> VenueNumericCode:
    """签发一条数字码并写库。

    - venue 必须存在；
    - hours 非空则设置过期时间；max_attempts 非空则设置错误次数上限；
    - 数字码一次性消费，签发时 used_at 为 NULL。
    """
    venue = session.get(Venue, venue_id)
    if venue is None:
        print(f"场地 {venue_id} 不存在。")
        raise SystemExit(1)

    expires_at = now_shanghai() + timedelta(hours=hours) if hours else None
    code = VenueNumericCode(
        venue_id=venue_id,
        code=_gen_code(),
        is_active=True,
        expires_at=expires_at,
        max_attempts=max_attempts,
        failed_attempts=0,
        used_at=None,
    )
    session.add(code)
    session.commit()
    return code


def revoke_numeric_code(session: Session, code: str) -> None:
    row = session.query(VenueNumericCode).filter(VenueNumericCode.code == code).first()
    if row is None:
        print("数字码不存在。")
        raise SystemExit(1)
    row.is_active = False
    session.commit()
    print(f"已撤销数字码 id={row.id} venue_id={row.venue_id}")


def list_numeric_codes(session: Session, venue_id: int | None) -> None:
    q = session.query(VenueNumericCode)
    if venue_id is not None:
        q = q.filter(VenueNumericCode.venue_id == venue_id)
    rows = q.order_by(VenueNumericCode.id.desc()).all()
    if not rows:
        print("（无数字码）")
        return
    print(f"{'id':>4}  {'venue_id':>8}  {'code':>8}  {'active':<6}  {'used':<5}  "
          f"{'failed':>6}  {'max_attempts':>12}  {'expires_at':<19}")
    for c in rows:
        exp = c.expires_at.strftime("%Y-%m-%dT%H:%M:%S") if c.expires_at else "-"
        used = "Y" if c.used_at is not None else "N"
        maxa = "-" if c.max_attempts is None else str(c.max_attempts)
        print(f"{c.id:>4}  {c.venue_id:>8}  {c.code:>8}  {str(c.is_active):<6}  {used:<5}  "
              f"{c.failed_attempts:>6}  {maxa:>12}  {exp:<19}")


def main() -> int:
    parser = argparse.ArgumentParser(description="场地数字码签发工具（签到备用入口）")
    parser.add_argument("--venue-id", type=int, default=None, help="场地 ID")
    parser.add_argument("--hours", type=int, default=None, help="有效小时数（None=不过期）")
    parser.add_argument("--max-attempts", type=int, default=None, help="最大错误次数（None=不限）")
    parser.add_argument("--revoke", action="store_true", help="撤销数字码（需配合 --code）")
    parser.add_argument("--code", type=str, default=None, help="要撤销的数字码")
    parser.add_argument("--list", action="store_true", help="列出数字码")
    args = parser.parse_args()

    session: Session = get_session_factory()()
    try:
        if args.list:
            list_numeric_codes(session, args.venue_id)
            return 0
        if args.revoke:
            if not args.code:
                print("撤销需提供 --code。")
                return 2
            revoke_numeric_code(session, args.code)
            return 0
        if args.venue_id is None:
            print("请提供 --venue-id。")
            return 2

        code = create_numeric_code(
            session, args.venue_id, args.hours, args.max_attempts
        )
        print("已生成数字码：")
        print(f"  id           = {code.id}")
        print(f"  venue_id     = {code.venue_id}")
        print(f"  code         = {code.code}")
        print(f"  is_active    = {code.is_active}")
        print(f"  expires_at   = {code.expires_at}")
        print(f"  max_attempts = {code.max_attempts}")
        print()
        print("在签到页选择「数字码签到」并输入该数字码即可完成真实签到。")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
