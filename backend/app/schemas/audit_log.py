"""管理端操作日志只读 DTO（阶段七 S7-P0-1）。

仅用于管理后台展示审计日志，不提供删除/修改/清空能力；
AuditLog 为追加式审计记录，接口只读，字段严格对齐 AuditLog 模型。
"""
from __future__ import annotations

from pydantic import BaseModel


class AuditLogItem(BaseModel):
    """审计日志列表项（字段对齐 AuditLog 模型，不虚构字段）。

    - detail：写入时即为 JSON 文本且不含密码/token/secret/jwt 等敏感字段，
      这里原样返回；前端自行 parse。
    - operator_name：通过 operator relationship 冗余返回操作者姓名，便于展示。
    - ip_address：来源 IP；写入端当前未统一填充，可能为空。
    """

    id: int
    operator_id: int | None = None
    operator_name: str | None = None
    action: str
    target_type: str | None = None
    target_id: int | None = None
    detail: str | None = None
    ip_address: str | None = None
    created_at: str | None = None


class AuditLogListData(BaseModel):
    """审计日志分页响应。"""

    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int
