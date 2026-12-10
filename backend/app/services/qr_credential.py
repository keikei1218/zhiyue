"""签到凭证服务端联合校验（S5-1-A 安全加固）。

本模块是 ``checkin`` 链路的**唯一凭证判定入口**，独立于生成工具。
「生成脚本侧有环境限制」不能替代服务端门控：即使生产库里被误导入了
development 凭证，服务端也必须拒绝。

判定原则（fail-closed）：
- 应用环境必须是已知值 ``development`` / ``test`` / ``production``；
  未知 / 缺失环境一律拒绝所有凭证（含正式凭证）。
- ``mode`` 必须是白名单中的精确字符串；None / 空串 / 非法值 / 历史无法识别
  的分类一律拒绝，不做大小写折叠、不做隐式补全。
- ``issuance`` 必须是本项目签发工具显式写入的可信来源；
  ``legacy``（0006 迁移前的历史凭证）一律拒绝。
- ``development`` 凭证仅在 ``development`` / ``test`` 环境允许；
  ``APP_ENV=production`` 时任何 development 凭证都必须被拒绝。
- 正式凭证必须同时具备：mode=production + 可信签发来源 + is_active +
  未过期 + venue_id 与预约场地一致。仅凭「库里存在一个 token」不成立。

所有拒绝原因对外统一映射为 30013（QR_VENUE_MISMATCH），避免凭证探测；
内部日志只记录 reason 与凭证 ID，不记录 token / 口令 / JWT Secret / 数据库密码。
"""
from __future__ import annotations

from datetime import datetime

from app.models.venue_qr_credential import (
    CREDENTIAL_MODE_DEVELOPMENT,
    CREDENTIAL_MODE_PRODUCTION,
    CREDENTIAL_MODES,
    CREDENTIAL_TRUSTED_ISSUANCES,
)

APP_ENV_DEVELOPMENT = "development"
APP_ENV_TEST = "test"
APP_ENV_PRODUCTION = "production"

# 已知环境白名单。未列入（含空串 / None / 拼写错误）一律 fail-closed。
KNOWN_APP_ENVS: frozenset[str] = frozenset(
    {APP_ENV_DEVELOPMENT, APP_ENV_TEST, APP_ENV_PRODUCTION}
)
# development 测试码允许运行的环境。
DEV_CREDENTIAL_ALLOWED_ENVS: frozenset[str] = frozenset(
    {APP_ENV_DEVELOPMENT, APP_ENV_TEST}
)

# 拒绝原因（仅用于日志与测试断言，不返回给客户端）。
REASON_OK = "ok"
REASON_UNKNOWN_APP_ENV = "unknown_app_env"
REASON_MISSING_MODE = "missing_mode"
REASON_INVALID_MODE = "invalid_mode"
REASON_UNTRUSTED_ISSUANCE = "untrusted_issuance"
REASON_REVOKED = "revoked"
REASON_EXPIRED = "expired"
REASON_VENUE_MISMATCH = "venue_mismatch"
REASON_DEV_CREDENTIAL_NOT_ALLOWED = "dev_credential_not_allowed_in_env"


def is_development_environment(app_env: object) -> bool:
    """是否为允许生成 / 使用 development 测试码的环境。"""
    return isinstance(app_env, str) and app_env in DEV_CREDENTIAL_ALLOWED_ENVS


def validate_credential(
    *,
    app_env: object,
    mode: object,
    issuance: object,
    is_active: object,
    expires_at: datetime | None,
    venue_id: object,
    expected_venue_id: int,
    now: datetime,
) -> tuple[bool, str]:
    """联合校验一条签到凭证是否可用于签到。

    返回 ``(allowed, reason)``。该函数不访问数据库，便于穷举边界；
    真正落地时由 ``booking_service._get_valid_credential`` 从真实 MySQL
    读取行后调用本函数，拒绝统一映射为 30013。
    """
    # 1) 环境：未知值 fail-closed，连正式凭证也不放行。
    if not isinstance(app_env, str) or app_env not in KNOWN_APP_ENVS:
        return False, REASON_UNKNOWN_APP_ENV

    # 2) mode：缺失 / 非字符串 / 非法值一律拒绝。
    if mode is None:
        return False, REASON_MISSING_MODE
    if not isinstance(mode, str) or mode not in CREDENTIAL_MODES:
        return False, REASON_INVALID_MODE

    # 3) 签发来源：历史 / 来源不明凭证不得被当成正式凭证。
    if not isinstance(issuance, str) or issuance not in CREDENTIAL_TRUSTED_ISSUANCES:
        return False, REASON_UNTRUSTED_ISSUANCE

    # 4) 有效状态与过期时间。
    if is_active is not True:
        return False, REASON_REVOKED
    if expires_at is not None and now > expires_at:
        return False, REASON_EXPIRED

    # 5) 场地绑定。
    if venue_id != expected_venue_id:
        return False, REASON_VENUE_MISMATCH

    # 6) development 凭证的环境门控（production 一律拒绝）。
    if mode == CREDENTIAL_MODE_DEVELOPMENT and app_env not in DEV_CREDENTIAL_ALLOWED_ENVS:
        return False, REASON_DEV_CREDENTIAL_NOT_ALLOWED

    # 7) 正式凭证：mode=production 且上述条件全部满足才成立。
    if mode != CREDENTIAL_MODE_PRODUCTION and mode != CREDENTIAL_MODE_DEVELOPMENT:
        return False, REASON_INVALID_MODE  # pragma: no cover - 白名单已覆盖

    return True, REASON_OK
