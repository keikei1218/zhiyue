"""AI 自然语言找位接口（阶段七 7-D）。

- POST /api/ai/find  自然语言找位（学生，需登录）

返回：解析出的结构化条件 + 真实空档候选（复用 availability service）。
AI 不可用时降级为规则解析，并在响应中标记 degraded + degrade_reason。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.codes import Code
from app.core.database import DB_READY, get_db
from app.core.responses import ApiError, ok
from app.models.user import User
from app.schemas.ai_find import AiFindRequest
from app.services import ai_find

logger = logging.getLogger("app.ai_find_api")

router = APIRouter(prefix="/ai", tags=["ai-find"])


def _require_db() -> None:
    if not DB_READY:
        raise ApiError(Code.INTERNAL_ERROR, "服务暂时不可用", http_status=500)


@router.post("/find")
def ai_find_venues(
    payload: AiFindRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """AI 找位：自然语言 -> 结构化条件 -> 真实空档候选。

    - 学生需登录（停权状态由 availability/预约创建最终校验，本接口不额外拦截）；
    - 字段不全时返回 missing_hint，引导用户补充；
    - AI 不可用时 degraded=true，规则解析兜底。
    """
    _require_db()
    data = ai_find.find_venues_by_ai(db, payload.query)
    return ok(data.model_dump())
