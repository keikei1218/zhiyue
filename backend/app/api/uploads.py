"""文件上传接口（阶段七 7-E）。

- POST /api/uploads/images  上传图片（管理员认证）

权限：仅 VENUE_ADMIN / COLLEGE_ADMIN 可上传（学生不可）。
文件类型 / 大小由 StorageService 白名单校验；密钥绝不下发前端。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, UploadFile, File
from fastapi.responses import JSONResponse

from app.api.deps import get_current_user
from app.core import scopes
from app.core.codes import Code
from app.core.responses import fail, ok
from app.models.user import User
from app.schemas.upload import UploadData
from app.services.storage_service import (
    StorageError,
    StorageUnavailable,
    storage_service,
)

logger = logging.getLogger("app.upload")

router = APIRouter(prefix="/uploads", tags=["uploads"])


def _require_admin(user: User) -> None:
    if not scopes.has_role(user, scopes.ROLE_VENUE_ADMIN, scopes.ROLE_COLLEGE_ADMIN):
        from app.core.responses import ApiError

        raise ApiError(Code.FORBIDDEN, "仅管理员可上传图片", http_status=403)


@router.post("/images")
async def upload_image(
    file: UploadFile = File(..., description="图片文件"),
    user: User = Depends(get_current_user),
) -> dict:
    """上传场地图片（管理员认证）。

    返回 object_key / url / file_type / file_size / uploaded_at。
    无真实云桶时（s3 未配置）返回 503，不伪造上传成功。
    """
    _require_admin(user)

    data = await file.read()
    try:
        result = storage_service.upload_image(
            filename=file.filename or "image",
            content_type=file.content_type,
            data=data,
        )
    except StorageUnavailable as exc:
        return JSONResponse(
            status_code=503,
            content=fail(Code.INTERNAL_ERROR, f"对象存储不可用：{exc}"),
        )
    except StorageError as exc:
        from app.core.responses import ApiError

        raise ApiError(Code.VALIDATION_ERROR, str(exc), http_status=422)

    return ok(
        UploadData(
            object_key=result.object_key,
            url=result.url,
            file_type=result.file_type,
            file_size=result.file_size,
            uploaded_at=result.uploaded_at,
        ).model_dump()
    )
