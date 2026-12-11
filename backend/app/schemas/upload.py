"""文件上传相关 Schema（阶段七 7-E）。"""
from __future__ import annotations

from pydantic import BaseModel


class UploadData(BaseModel):
    """图片上传响应 data。"""

    object_key: str
    url: str
    file_type: str
    file_size: int
    uploaded_at: str
