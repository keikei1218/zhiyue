"""场地数字码签到验证服务（签到双通道：数字码备用入口）。

本模块是数字码签到链路的**唯一凭证判定入口**，与二维码凭证服务
``services.qr_credential`` 职责平行，但复用同一套签到状态转换逻辑
（见 ``services.booking_service``）。

判定原则（fail-closed）：
- 数字码不存在 → 拒绝（统一映射为 30013，避免凭证探测）；
- 数字码未显式有效（is_active 非 True）→ 拒绝；
- 已过期（expires_at 早于当前）→ 拒绝；
- 场地不匹配（code 绑定 venue 与预约 venue 不一致）→ 拒绝；
- 已使用（used_at 非空，一次性消费）→ 拒绝；
- 错误次数超限（max_attempts 非空且 failed_attempts >= max_attempts）→ 拒绝。

所有拒绝对外统一映射为 30013（QR_VENUE_MISMATCH），不区分具体原因；
内部日志只记录数字码 ID 与 reason，不记录数字码内容，避免泄露。
"""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.codes import BUSINESS_CODES
from app.core.responses import ApiError
from app.models.venue_numeric_code import VenueNumericCode

logger = logging.getLogger("app.numeric_code")

# 拒绝原因（仅用于日志与测试断言，不返回给客户端）。
REASON_OK = "ok"
REASON_NOT_FOUND = "not_found"
REASON_REVOKED = "revoked"
REASON_EXPIRED = "expired"
REASON_VENUE_MISMATCH = "venue_mismatch"
REASON_ALREADY_USED = "already_used"
REASON_ATTEMPTS_EXCEEDED = "attempts_exceeded"


def _reject(reason: str, code_id: int | None, venue_id: int) -> ApiError:
    """统一拒绝：对外 30013，对内记录 reason（不记数字码内容）。"""
    logger.warning(
        "numeric code rejected: code_id=%s reason=%s venue_id=%s",
        code_id, reason, venue_id,
    )
    return ApiError(BUSINESS_CODES["QR_VENUE_MISMATCH"], "数字码无效或与预约场地不匹配")


def find_valid_numeric_code(
    db: Session, *, code: str, venue_id: int, now: datetime
) -> VenueNumericCode:
    """校验数字码是否可用于指定场地的签到（fail-closed）。

    返回有效数字码行；任何失败原因统一抛 30013。

    错误次数语义：当提交的 ``code`` **真实存在**，但因场地不匹配 / 过期 /
    撤销 / 已使用 / 超次等原因被拒绝时，视为对该数字码的一次失败尝试，
    就地累加 ``failed_attempts`` 并用**独立短事务提交**（不依赖外层事务，
    即使调用方随后 rollback 也不会丢失）。不存在（``not_found``）的数字码
    无法定位到具体行，不累加——这避免通过"猜码"探测出某个码是否存在。

    - 数字码以 ``code`` 精确匹配（不做大小写折叠 / 去空格之外的归一化，
      调用方已 strip；内部仍以原始字符串严格比对）；
    - 场地不匹配 / 已使用 / 已过期 / 撤销 / 超次一律拒绝并累加错误次数。
    """
    row = (
        db.query(VenueNumericCode)
        .filter(VenueNumericCode.code == code)
        .first()
    )
    if row is None:
        raise _reject(REASON_NOT_FOUND, None, venue_id)

    # 数字码存在但校验失败 → 累加该数字码的失败次数（独立短事务提交）。
    def _fail(reason: str) -> ApiError:
        if row.max_attempts is not None:
            row.failed_attempts = (row.failed_attempts or 0) + 1
            try:
                db.commit()
            except Exception:  # noqa: BLE001 - 累加失败不阻断主流程
                db.rollback()
        return _reject(reason, row.id, venue_id)

    if row.is_active is not True:
        raise _fail(REASON_REVOKED)

    if row.expires_at is not None and now > row.expires_at:
        raise _fail(REASON_EXPIRED)

    if row.venue_id != venue_id:
        raise _fail(REASON_VENUE_MISMATCH)

    if row.used_at is not None:
        raise _fail(REASON_ALREADY_USED)

    if row.max_attempts is not None and row.failed_attempts >= row.max_attempts:
        raise _fail(REASON_ATTEMPTS_EXCEEDED)

    return row
