"""AI 自然语言找位 Schema（阶段七 7-D）。

结构化字段命名与现有 API Contract 统一：
- date: YYYY-MM-DD（北京时间）
- start_time / end_time: HH:MM（24 小时制，30 分钟刻度）
- participant_count: 预计人数
- category: 场地分类（受控枚举，可空）
- equipment: 所需设备（受控枚举数组，可空）
- preferences: 偏好描述（自由文本，供模型记录，不参与硬筛选）
- missing_fields: 缺失的必填字段列表（引导用户补充）
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

from app.core.venue_catalog import VENUE_CATEGORIES, VENUE_EQUIPMENTS

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class AiFindRequest(BaseModel):
    """AI 找位请求。"""

    query: str = Field(..., min_length=1, max_length=500, description="自然语言找位需求")


class AiParsedCondition(BaseModel):
    """AI 解析出的结构化预约条件。"""

    date: str | None = Field(None, description="预约日期 YYYY-MM-DD（北京时间）")
    start_time: str | None = Field(None, description="开始时间 HH:MM")
    end_time: str | None = Field(None, description="结束时间 HH:MM")
    participant_count: int | None = Field(None, ge=1, description="预计人数")
    category: str | None = Field(None, description="场地分类（受控枚举）")
    equipment: list[str] = Field(default_factory=list, description="所需设备（受控枚举）")
    preferences: str | None = Field(None, description="偏好描述（自由文本）")
    missing_fields: list[str] = Field(default_factory=list, description="缺失字段提示")

    @field_validator("date")
    @classmethod
    def _date_valid(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not _DATE_RE.match(v):
            raise ValueError("date 格式必须为 YYYY-MM-DD")
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def _time_valid(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not _TIME_RE.match(v):
            raise ValueError("时间格式必须为 HH:MM")
        return v

    @field_validator("category")
    @classmethod
    def _category_valid(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if v not in VENUE_CATEGORIES:
            raise ValueError(f"分类仅支持 {VENUE_CATEGORIES}")
        return v

    @field_validator("equipment")
    @classmethod
    def _equipment_valid(cls, v: list[str]) -> list[str]:
        for code in v:
            if code not in VENUE_EQUIPMENTS:
                raise ValueError(f"设备仅支持 {VENUE_EQUIPMENTS}")
        return list(dict.fromkeys(v))


class AiCandidate(BaseModel):
    """AI 候选场地（复用空档查询结果）。"""

    venue_id: int
    display_name: str
    category: str | None = None
    category_label: str | None = None
    building: str | None = None
    location: str | None = None
    capacity: int | None = None
    equipment: list[str] = Field(default_factory=list)
    equipment_labels: list[str] = Field(default_factory=list)
    date: str
    start_time: str
    end_time: str
    requires_approval: bool = False
    recommend_reason: str | None = None


class AiFindData(BaseModel):
    """AI 找位响应 data。"""

    parsed: AiParsedCondition
    candidates: list[AiCandidate] = Field(default_factory=list)
    degraded: bool = False
    degrade_reason: str | None = None
    missing_hint: str | None = None
