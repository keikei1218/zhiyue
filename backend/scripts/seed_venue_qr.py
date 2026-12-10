"""场地签到凭证生成工具（S5-1 / S5-1-A 加固）。

用途：为指定场地生成「开发测试码」或「正式场地码」签到凭证，
供微信开发者工具模拟器 / 自动化测试 / 课程开发测试使用。

安全约束：
- development 测试码仅允许在 ``APP_ENV=development`` / ``APP_ENV=test`` 生成；
  ``APP_ENV=production``（以及任何未知环境值）一律拒绝，且不写库。
- 每条凭证必须显式写入 ``mode`` 与 ``issuance='seed_tool'``；
  0006 迁移前的历史凭证是 ``legacy``，服务端 fail-closed 一律拒绝，需要重新签发。
- token 使用 secrets.token_urlsafe(32)，不可预测、非连续 ID。
- 不输出数据库密码、JWT Secret、账号口令或用户 Token；
  ``--list`` 在 production 环境自动遮蔽 token。
- 生成的 token 会打印到终端（供人工复制到模拟器测试码输入框），
  不写入 Git 忽略文件之外的地方。

用法（在 backend 目录下）：
    .venv/Scripts/python.exe scripts/seed_venue_qr.py --venue-id 1 --mode development
    .venv/Scripts/python.exe scripts/seed_venue_qr.py --venue-id 1 --mode production --hours 24
    .venv/Scripts/python.exe scripts/seed_venue_qr.py --venue-id 1 --revoke --token <token>
    .venv/Scripts/python.exe scripts/seed_venue_qr.py --list --venue-id 1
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
from app.models.venue_qr_credential import (  # noqa: E402
    CREDENTIAL_ISSUANCE_SEED_TOOL,
    CREDENTIAL_MODE_DEVELOPMENT,
    CREDENTIAL_MODE_PRODUCTION,
    CREDENTIAL_MODES,
    VenueQrCredential,
)
from app.services.qr_credential import is_development_environment  # noqa: E402


def _gen_token() -> str:
    return secrets.token_urlsafe(32)


def require_development_environment(app_env: str) -> None:
    """development 测试码仅允许在 development/test 环境生成（生成侧门控）。

    服务端还有独立的 ``validate_credential`` 门控；本函数只是第一道防线。
    未知环境值同样 fail-closed 拒绝。
    """
    if not is_development_environment(app_env):
        print(f"拒绝：开发测试码仅允许在 development/test 环境生成（当前 APP_ENV={app_env}）。")
        raise SystemExit(1)


def create_credential(
    session: Session,
    venue_id: int,
    mode: str,
    hours: int | None,
    *,
    app_env: str,
) -> VenueQrCredential:
    """签发一条凭证并写库；production 环境下拒绝 development 测试码。

    ``app_env`` 必须由调用方（CLI / 测试）显式传入，避免从模块全局状态隐式取值。
    """
    if mode not in CREDENTIAL_MODES:
        print(f"拒绝：非法凭证模式 {mode!r}。")
        raise SystemExit(1)
    if mode == CREDENTIAL_MODE_DEVELOPMENT:
        require_development_environment(app_env)

    venue = session.get(Venue, venue_id)
    if venue is None:
        print(f"场地 {venue_id} 不存在。")
        raise SystemExit(1)

    expires_at = now_shanghai() + timedelta(hours=hours) if hours else None
    cred = VenueQrCredential(
        venue_id=venue_id,
        token=_gen_token(),
        # 显式写入，绝不依赖任何默认值（0006 已移除 mode 的 server_default）。
        mode=mode,
        issuance=CREDENTIAL_ISSUANCE_SEED_TOOL,
        is_active=True,
        expires_at=expires_at,
    )
    session.add(cred)
    session.commit()
    return cred


def revoke_credential(session: Session, token: str) -> None:
    cred = session.query(VenueQrCredential).filter(VenueQrCredential.token == token).first()
    if cred is None:
        print("凭证不存在（未输出 token）。")
        raise SystemExit(1)
    cred.is_active = False
    session.commit()
    print(f"已撤销凭证 id={cred.id} venue_id={cred.venue_id}")


def list_credentials(session: Session, venue_id: int | None, *, app_env: str) -> None:
    q = session.query(VenueQrCredential)
    if venue_id is not None:
        q = q.filter(VenueQrCredential.venue_id == venue_id)
    rows = q.order_by(VenueQrCredential.id.desc()).all()
    if not rows:
        print("（无凭证）")
        return
    # 生产环境遮蔽 token，避免终端 / 日志泄露完整凭证。
    show_token = is_development_environment(app_env)
    print(f"{'id':>4}  {'venue_id':>8}  {'mode':<12}  {'issuance':<10}  {'active':<6}  {'expires_at':<19}  token")
    for c in rows:
        exp = c.expires_at.strftime("%Y-%m-%dT%H:%M:%S") if c.expires_at else "-"
        token = c.token if show_token else (c.token[:4] + "***")
        print(f"{c.id:>4}  {c.venue_id:>8}  {c.mode:<12}  {c.issuance:<10}  {str(c.is_active):<6}  {exp:<19}  {token}")


def main() -> int:
    parser = argparse.ArgumentParser(description="场地签到凭证生成工具（S5-1-A）")
    parser.add_argument("--venue-id", type=int, default=None, help="场地 ID")
    parser.add_argument("--mode", choices=CREDENTIAL_MODES, default=CREDENTIAL_MODE_DEVELOPMENT,
                        help="凭证模式：development（测试码）/ production（正式场地码）")
    parser.add_argument("--hours", type=int, default=None, help="有效小时数（None=不过期）")
    parser.add_argument("--revoke", action="store_true", help="撤销凭证（需配合 --token）")
    parser.add_argument("--token", type=str, default=None, help="要撤销的凭证 token")
    parser.add_argument("--list", action="store_true", help="列出凭证")
    args = parser.parse_args()

    app_env = settings.app_env
    session: Session = get_session_factory()()
    try:
        if args.list:
            list_credentials(session, args.venue_id, app_env=app_env)
            return 0
        if args.revoke:
            if not args.token:
                print("撤销需提供 --token。")
                return 2
            revoke_credential(session, args.token)
            return 0
        if args.venue_id is None:
            print("请提供 --venue-id。")
            return 2

        cred = create_credential(
            session, args.venue_id, args.mode, args.hours, app_env=app_env
        )
        label = "开发测试码" if cred.mode == CREDENTIAL_MODE_DEVELOPMENT else "正式场地码"
        print(f"已生成{label}：")
        print(f"  id        = {cred.id}")
        print(f"  venue_id  = {cred.venue_id}")
        print(f"  mode      = {cred.mode}")
        print(f"  issuance  = {cred.issuance}")
        print(f"  is_active = {cred.is_active}")
        print(f"  expires_at= {cred.expires_at}")
        print(f"  token     = {cred.token}")
        print()
        print("在微信开发者工具模拟器签到页输入该 token 即可测试（页面会标注「测试码」）。")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
