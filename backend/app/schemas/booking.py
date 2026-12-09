"""预约创建请求 / 响应 Schema（S4-3）。

设计约束：
- 时间一律北京时间墙钟 ``YYYY-MM-DDTHH:mm:ss``，不带 ``Z``、不带偏移；
- 显式区分「字段未提交」与「提交了 null / false / []」，供 D-2 规则判定使用；
- 服务端生成的 ``matched_rules`` / 状态不接受客户端提交。
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time_utils import SHANGHAI, format_shanghai

# 参与人数兜底范围（容量未配置且无人数额度规则时的合法输入区间）。
_PARTICIPANTS_MIN = 1
_PARTICIPANTS_MAX = 10000


class BookingCreateRequest(BaseModel):
    """预约创建请求。

    特殊预约四类字段全部可空，是否必填由场地的启用规则决定（D-2 / D-10），
    不在 Schema 层做「一刀切必填」。
    """

    model_config = ConfigDict(extra="forbid")

    venue_id: int = Field(ge=1, description="场地 ID")
    start_at: datetime = Field(description="预约开始时间（北京时间）")
    end_at: datetime = Field(description="预约结束时间（北京时间）")

    expected_participants: int | None = Field(
        default=None, ge=_PARTICIPANTS_MIN, le=_PARTICIPANTS_MAX, description="预计参与人数"
    )
    activity_type: str | None = Field(default=None, max_length=32, description="活动类型")
    has_external_participants: bool | None = Field(default=None, description="是否有校外人员")
    requested_equipment: list[str] | None = Field(default=None, description="申请的特殊设备类型")

    @field_validator("start_at", "end_at", mode="after")
    @classmethod
    def _normalize_to_shanghai(cls, value: datetime) -> datetime:
        """带时区的时间换算为北京时间墙钟；不带时区视为已经是北京时间。

        不裁剪微秒：微秒级输入会在 30 分钟网格校验中被拒绝，避免静默取整。
        """
        if value.tzinfo is not None:
            value = value.astimezone(SHANGHAI).replace(tzinfo=None)
        return value

    @field_validator("requested_equipment", mode="after")
    @classmethod
    def _strip_equipment(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("requested_equipment 只能包含字符串")
            item = item.strip()
            if not item:
                raise ValueError("requested_equipment 不允许空字符串")
            cleaned.append(item)
        return cleaned


class MatchedRuleItem(BaseModel):
    """命中的特殊预约规则快照项。"""

    rule_type: str
    reason: str


class BookingCreateData(BaseModel):
    """预约创建成功响应数据。"""

    id: int
    booking_no: str
    venue_id: int
    venue_name: str
    user_id: int
    start_at: str
    end_at: str
    status: str
    requires_approval: bool
    matched_rules: list[MatchedRuleItem] = Field(default_factory=list)
    expected_participants: int | None = None
    activity_type: str | None = None
    has_external_participants: bool | None = None
    requested_equipment: list[str] | None = None
    created_at: str | None = None

    @classmethod
    def build(
        cls,
        *,
        booking_id: int,
        booking_no: str,
        venue_id: int,
        venue_name: str,
        user_id: int,
        start_at: datetime,
        end_at: datetime,
        status: str,
        requires_approval: bool,
        matched_rules: list[dict],
        expected_participants: int | None,
        activity_type: str | None,
        has_external_participants: bool | None,
        requested_equipment: list[str] | None,
        created_at: datetime | None,
    ) -> "BookingCreateData":
        return cls(
            id=booking_id,
            booking_no=booking_no,
            venue_id=venue_id,
            venue_name=venue_name,
            user_id=user_id,
            start_at=format_shanghai(start_at),
            end_at=format_shanghai(end_at),
            status=status,
            requires_approval=requires_approval,
            matched_rules=[MatchedRuleItem(**item) for item in matched_rules],
            expected_participants=expected_participants,
            activity_type=activity_type,
            has_external_participants=has_external_participants,
            requested_equipment=requested_equipment,
            created_at=format_shanghai(created_at) if created_at else None,
        )
