"""场地管理相关 schema（S3-2）。

字段严格对齐 API_CONTRACT_V1.md 第 3 节与第 9.1 节；
本轮仅包含已存在及已确认字段（不含 type/equipment/image）。
"""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator, model_validator

# 时间格式：HH:MM（24 小时制，阶段三不支持跨午夜）。
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


# 场地状态合法值。
VENUE_STATUS_ENABLED = "ENABLED"
VENUE_STATUS_DISABLED = "DISABLED"
VENUE_STATUSES = (VENUE_STATUS_ENABLED, VENUE_STATUS_DISABLED)


class VenueBrief(BaseModel):
    """场地列表/详情基础信息。

    管理端列表（admin_list_venues）会在本结构基础上额外携带 weekly_hours
    （见 VenueBriefWithHours），公开列表/详情同样携带 weekly_hours。
    """

    id: int
    name: str
    location: str | None = None
    status: str
    college_id: int | None = None
    college_name: str | None = None
    capacity: int | None = None
    description: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class VenueListData(BaseModel):
    """场地列表响应 data（统一分页结构，items 携带 weekly_hours）。"""

    items: list["VenueBriefWithHours"]
    total: int
    page: int
    page_size: int


class VenueCreateRequest(BaseModel):
    """新增场地请求体。"""

    name: str = Field(..., max_length=100, description="场地名称")
    location: str | None = Field(None, max_length=200, description="位置")
    capacity: int | None = Field(None, ge=1, description="容量（可空，空=未配置，非空须>0）")
    description: str | None = Field(None, description="场地描述")

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("场地名称不能为空")
        return v


class VenueUpdateRequest(BaseModel):
    """编辑场地请求体（全部可选，仅更新传入字段）。"""

    name: str | None = Field(None, max_length=100, description="场地名称")
    location: str | None = Field(None, max_length=200, description="位置")
    capacity: int | None = Field(None, ge=1, description="容量（可空，空=未配置，非空须>0）")
    description: str | None = Field(None, description="场地描述")

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("场地名称不能为空")
        return v


class VenueStatusRequest(BaseModel):
    """启用/停用场地请求体。"""

    status: str = Field(..., description="ENABLED / DISABLED")

    @field_validator("status")
    @classmethod
    def _status_valid(cls, v: str) -> str:
        if v not in VENUE_STATUSES:
            raise ValueError(f"状态仅支持 {VENUE_STATUSES}")
        return v


# ============================ 开放时间（S3-3） ============================


def _minutes_of(hhmm: str) -> int:
    """HH:MM -> 当天分钟数（0~1439）。"""
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


class HourItem(BaseModel):
    """单条开放时间（按星期）。"""

    weekday: int | None = Field(..., description="星期 0-6，null=每天")
    open_time: str = Field(..., description="HH:MM")
    close_time: str = Field(..., description="HH:MM")

    @field_validator("weekday")
    @classmethod
    def _weekday_valid(cls, v: int | None) -> int | None:
        if v is not None and not (0 <= v <= 6):
            raise ValueError("weekday 必须为 0-6 或 null")
        return v

    @field_validator("open_time", "close_time")
    @classmethod
    def _time_valid(cls, v: str) -> str:
        if not _TIME_RE.match(v):
            raise ValueError("时间格式必须为 HH:MM")
        return v

    @model_validator(mode="after")
    def _range_valid(self) -> "HourItem":
        if _minutes_of(self.open_time) >= _minutes_of(self.close_time):
            # 含 open == close（零时长）与 open > close（跨午夜）两种情况。
            raise ValueError("open_time 必须早于 close_time，且不支持跨午夜")
        return self


class VenueHoursReplaceRequest(BaseModel):
    """整体替换开放时间请求体。空数组表示清空配置。"""

    hours: list[HourItem] = Field(..., description="开放时间列表，空数组=清空")

    @model_validator(mode="after")
    def _validate_set(self) -> "VenueHoursReplaceRequest":
        has_null = any(h.weekday is None for h in self.hours)
        has_specific = any(h.weekday is not None for h in self.hours)
        if has_null and has_specific:
            raise ValueError("每天通用配置（weekday=null）不能与具体星期配置混用")

        # 同一天（weekday 相同）的区间不得重复或重叠，允许首尾紧邻。
        buckets: dict[int | None, list[tuple[int, int]]] = {}
        for h in self.hours:
            buckets.setdefault(h.weekday, []).append(
                (_minutes_of(h.open_time), _minutes_of(h.close_time))
            )
        for wd, intervals in buckets.items():
            intervals.sort()
            for i in range(1, len(intervals)):
                prev_end = intervals[i - 1][1]
                cur_start = intervals[i][0]
                if cur_start < prev_end:
                    # 重叠（首尾紧邻 cur_start == prev_end 是允许的）。
                    raise ValueError("同一天开放区间不得重叠")
        return self


class VenueHoursResponse(BaseModel):
    """开放时间查询响应 data。"""

    venue_id: int
    hours: list[HourItem]


class VenueBriefWithHours(VenueBrief):
    """公开场地信息 + 每周开放时间（S3-3 兼容扩展）。"""

    weekly_hours: list[HourItem] = Field(default_factory=list)


# ============================ 维护窗口（S3-4） ============================

# 服务端统一按北京时间存储与返回（契约 1.4）；带时区偏移的输入先换算为东八区再去掉 tzinfo，
# 避免客户端提交 UTC（如 02:00Z）被当作北京时间原样入库导致整体偏移 8 小时（S3-7 发现）。
_SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def _to_shanghai_naive(dt: datetime) -> datetime:
    """带时区的时间换算为北京时间（naive）；无时区视为已是北京时间。"""
    if dt.tzinfo is not None:
        return dt.astimezone(_SHANGHAI_TZ).replace(tzinfo=None)
    return dt


class VenueMaintenanceCreateRequest(BaseModel):
    """创建维护窗口请求体。时间 ISO 8601（Asia/Shanghai）。"""

    start_at: datetime = Field(..., description="维护开始时间 ISO 8601")
    end_at: datetime = Field(..., description="维护结束时间 ISO 8601")
    reason: str | None = Field(None, max_length=255, description="维护原因（可选）")

    @model_validator(mode="after")
    def _range_valid(self) -> "VenueMaintenanceCreateRequest":
        # 先归一化时区再比较，保证「带偏移的同一时刻」判断正确。
        self.start_at = _to_shanghai_naive(self.start_at)
        self.end_at = _to_shanghai_naive(self.end_at)
        if self.start_at >= self.end_at:
            raise ValueError("维护开始时间必须早于结束时间")
        return self


class MaintenanceItem(BaseModel):
    """维护窗口记录。"""

    id: int
    venue_id: int
    start_at: str
    end_at: str
    reason: str | None = None


class AffectedBookingBrief(BaseModel):
    """受维护窗口影响的预约简要信息。"""

    booking_id: int
    booking_no: str
    user_name: str | None = None
    start_at: str
    end_at: str
    status: str


class MaintenanceCreateResponse(BaseModel):
    """创建维护窗口响应 data（含受影响预约）。"""

    maintenance: MaintenanceItem
    affected_count: int
    affected_bookings: list[AffectedBookingBrief]


class MaintenanceListResponse(BaseModel):
    """维护窗口查询响应 data。"""

    venue_id: int
    items: list[MaintenanceItem]
