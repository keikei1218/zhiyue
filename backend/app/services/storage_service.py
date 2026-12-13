"""对象存储服务（阶段七 7-E）。

职责：文件上传 / 对象 key 生成 / 类型与大小校验 / 上传结果回传。
与具体云厂商解耦：通过 settings.storage_backend 选择 local 或 s3 后端。

安全约束：
- 密钥仅从后端环境变量读取，绝不下发到小程序 / 前端；
- local 后端仅用于开发联调，生产必须切换 s3（或等价云存储）；
- 文件类型做白名单校验，避免任意文件上传；
- 不把文件二进制写入 MySQL，只返回 object_key / url。

无真实云桶时（s3 未配置 bucket/凭据），s3 后端调用会抛出 StorageUnavailable，
由上层 API 转为明确错误提示，不伪造上传成功。
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger("app.storage")

# 允许上传的图片 MIME 类型（白名单）。
_ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
}

# 允许上传的扩展名（白名单，与 MIME 双重校验）。
_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# 单文件大小上限（5MB）。
_MAX_FILE_SIZE = 5 * 1024 * 1024


class StorageError(Exception):
    """存储服务错误。"""


class StorageUnavailable(StorageError):
    """存储后端未配置或不可用（如缺少云桶凭据）。"""


class StorageNotFound(StorageError):
    """对象不存在（删除 / 读取不存在的 key 时抛出）。"""


@dataclass
class UploadResult:
    """上传结果。"""

    object_key: str
    url: str
    file_type: str
    file_size: int
    uploaded_at: str


def _generate_key(file_type: str, ext: str) -> str:
    """生成对象 key：`uploads/YYYYMMDD/{uuid}.{ext}`，避免重名与路径注入。"""
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    name = uuid.uuid4().hex
    return f"uploads/{today}/{name}.{ext}"


def _validate_image(filename: str, content_type: str | None, size: int) -> str:
    """校验文件类型与大小，返回归一化的扩展名（不含点）。

    拒绝不支持的扩展名 / MIME / 超限文件。
    """
    if size <= 0:
        raise StorageError("空文件不允许上传")
    if size > _MAX_FILE_SIZE:
        raise StorageError(f"文件大小超过限制（最大 {_MAX_FILE_SIZE // (1024 * 1024)}MB）")

    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise StorageError("仅支持 jpg/png/gif/webp 图片")

    # MIME 校验：优先信任 content_type，缺失时仅按扩展名放行（开发环境兼容）。
    if content_type and content_type not in _ALLOWED_IMAGE_TYPES:
        raise StorageError("文件类型不受支持")
    return ext.lstrip(".")


class LocalStorage:
    """本地磁盘存储后端（开发联调用）。"""

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def save(self, key: str, data: bytes, content_type: str | None = None) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def public_url(self, key: str) -> str:
        return f"{settings.storage_base_url}/{key}"

    def delete(self, key: str) -> None:
        """删除本地对象（不存在视为幂等成功，不抛错）。"""
        path = self.root / key
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:  # pragma: no cover - 磁盘异常
            raise StorageError(f"删除对象失败：{exc}") from exc

    def presigned_get_url(self, key: str, expires: int = 3600) -> str:
        """本地后端无签名能力，直接返回公开 URL（开发联调用）。

        生产 s3 后端会返回真实短时签名 URL；本地模式仅用于开发，
        签名语义不适用，直接返回可访问地址即可。
        """
        return self.public_url(key)


class S3Storage:
    """AWS S3 兼容存储后端（生产用，懒加载 boto3，避免开发环境强制依赖）。

    腾讯云 COS 提供 S3 兼容接口，通过 endpoint_url 指向
    ``https://cos.<region>.myqcloud.com`` 即可复用本后端。
    """

    def __init__(self) -> None:
        self._client = None
        if not settings.s3_bucket:
            raise StorageUnavailable("对象存储未配置：缺少 S3_BUCKET")

    @property
    def client(self):
        if self._client is None:
            try:
                import boto3  # type: ignore
            except ImportError as exc:  # pragma: no cover - 依赖缺失
                raise StorageUnavailable("缺少 boto3 依赖，无法使用 s3 后端") from exc
            if not settings.s3_access_key_id or not settings.s3_secret_access_key:
                raise StorageUnavailable("对象存储凭据缺失：S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY")
            # 腾讯云 COS 仅接受 virtual-hosted-style 域名（bucket.cos.region.myqcloud.com），
            # 不接受 boto3 默认的 path-style（cos.region.myqcloud.com/bucket），否则报
            # PathStyleDomainForbidden。这里显式指定 addressing_style=virtual。
            from botocore.config import Config

            self._client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url or None,
                region_name=settings.s3_region or None,
                aws_access_key_id=settings.s3_access_key_id,
                aws_secret_access_key=settings.s3_secret_access_key,
                config=Config(s3={"addressing_style": "virtual"}),
            )
        return self._client

    def save(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )

    def public_url(self, key: str) -> str:
        if settings.s3_endpoint_url:
            base = settings.s3_endpoint_url.rstrip("/")
            return f"{base}/{settings.s3_bucket}/{key}"
        return f"https://{settings.s3_bucket}.s3.amazonaws.com/{key}"

    def delete(self, key: str) -> None:
        """删除对象（幂等：删除不存在的对象不报错）。"""
        self.client.delete_object(Bucket=settings.s3_bucket, Key=key)

    def presigned_get_url(self, key: str, expires: int = 3600) -> str:
        """生成私有桶对象的短时签名访问 URL（GET）。

        用于场地图片 / 签到照片 / 申诉附件等私有对象的受控访问：
        不把对象长期公开，凭签名 URL 在 expires 秒内有效。
        """
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": key},
            ExpiresIn=expires,
        )


class StorageService:
    """统一存储服务入口。"""

    def __init__(self) -> None:
        self._backend = self._build_backend()

    def _build_backend(self):
        if settings.storage_backend == "s3":
            return S3Storage()
        return LocalStorage(settings.storage_local_dir)

    def upload_image(
        self,
        *,
        filename: str,
        content_type: str | None,
        data: bytes,
    ) -> UploadResult:
        """上传一张图片，返回 UploadResult。"""
        ext = _validate_image(filename, content_type, len(data))
        key = _generate_key(content_type or "", ext)
        self._backend.save(key, data, content_type)
        url = self._backend.public_url(key)
        now = datetime.now(timezone.utc).isoformat()
        logger.info("storage upload ok: key=%s size=%d", key, len(data))
        return UploadResult(
            object_key=key,
            url=url,
            file_type=content_type or f"image/{ext}",
            file_size=len(data),
            uploaded_at=now,
        )

    def delete_object(self, key: str) -> None:
        """删除对象（幂等）。

        仅删除指定 key 的对象；不存在时静默成功。日志不输出密钥。
        """
        self._backend.delete(key)
        logger.info("storage delete ok: key=%s", key)

    def get_access_url(self, key: str, *, expires: int = 3600) -> str:
        """生成对象的短时访问 URL（私有桶用签名，本地用公开地址）。

        用于场地图片 / 签到照片等私有对象：后端鉴权通过后，
        返回短时有效链接，避免对象长期公开暴露。
        """
        return self._backend.presigned_get_url(key, expires=expires)


# 模块级单例。
storage_service = StorageService()
