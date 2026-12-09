"""北京时间工具（Q8）。

统一约定：
- 业务逻辑一律使用北京时间（Asia/Shanghai）墙钟；
- 对外字符串格式固定 ``YYYY-MM-DDTHH:mm:ss``，不带 ``Z``、不带偏移；
- 禁止在业务代码中直接使用裸 ``datetime.now()``。

本模块不依赖任何业务模块，可被 API / Service / Schema 共同引用。
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")

# 对外时间格式：与前端 / 契约保持一致。
DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"


def now_shanghai() -> datetime:
    """当前北京时间墙钟（naive，秒级，无微秒、无时区信息）。"""
    return datetime.now(SHANGHAI).replace(tzinfo=None, microsecond=0)


def to_shanghai_naive(value: datetime) -> datetime:
    """把 datetime 归一化为北京时间 naive 值。

    - 带时区：先换算到 Asia/Shanghai 再去除时区；
    - 不带时区：视为已经是北京时间，仅去掉微秒。
    """
    if value.tzinfo is not None:
        value = value.astimezone(SHANGHAI).replace(tzinfo=None)
    return value.replace(microsecond=0)


def format_shanghai(value: datetime) -> str:
    """格式化为契约时间字符串 ``YYYY-MM-DDTHH:mm:ss``（北京时间）。"""
    return to_shanghai_naive(value).strftime(DATETIME_FORMAT)


def format_shanghai_date(value: date) -> str:
    """格式化为 ``YYYY-MM-DD``。"""
    return value.strftime(DATE_FORMAT)
