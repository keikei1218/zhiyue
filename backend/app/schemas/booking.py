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


class BookingListItem(BaseModel):
    """本人预约列表项（S4-4）。

    与 API 契约 4.2 节对齐：列表项与详情项共用同一预约对象结构，
    字段与数据模型一一对应，不凭空新增数据库字段。
    列表至少保留契约约定的核心字段：id / booking_no / venue_id /
    venue_name / start_at / end_at / status。
    """

    id: int
    booking_no: str
    venue_id: int
    venue_name: str
    start_at: str
    end_at: str
    status: str
    expected_participants: int | None = None
    activity_type: str | None = None
    has_external_participants: bool | None = None
    requested_equipment: list[str] | None = None
    created_at: str | None = None


class BookingDetailData(BookingListItem):
    """本人预约详情（S4-4）。

    在列表项基础上补充仅详情可见的字段：user_id、签到/结束时间、
    扣分、审批信息与特殊规则快照。审批字段仅在数据真实存在时返回，
    不伪造审批人 / 意见 / 时间。
    """

    user_id: int
    check_in_at: str | None = None
    actual_end_at: str | None = None
    credit_deduction: int | None = None
    approved_by: int | None = None
    approved_at: str | None = None
    approve_comment: str | None = None
    matched_rules: dict | None = None


class BookingListData(BaseModel):
    """本人预约列表分页数据（S4-4）。"""

    items: list[BookingListItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


class BookingCancelData(BaseModel):
    """取消预约成功响应数据（S4-5）。

    与 API 契约 4.3 节对齐：返回预约 ID、变更后状态与本次扣分。
    ``credit_deduction`` 为 0（提前 ≥30 分钟）或 -5（提前不足 30 分钟），
    实际余额变化由 CreditRecord 承载，不在此重复返回。
    """

    id: int
    status: str
    credit_deduction: int


class BookingFinishData(BaseModel):
    """提前结束成功响应数据（S4-5）。

    与 API 契约 6.2 节对齐：返回预约 ID、变更后状态、
    服务端记录的实际结束时间与本次奖励分（+5）。
    """

    id: int
    status: str
    actual_end_at: str
    credit_added: int


# --------------------------------------------------------------------------
# S4-6：特殊预约审批
# --------------------------------------------------------------------------
DECISION_APPROVE = "APPROVE"
DECISION_REJECT = "REJECT"
_APPROVE_DECISIONS = {DECISION_APPROVE, DECISION_REJECT}


class ApproveRequest(BaseModel):
    """审批操作请求（S4-6）。

    与 API 契约 5.2 节对齐：
    - decision: APPROVE（通过）/ REJECT（拒绝）；
    - comment: 审批意见，可选，最长 255 字符（与 Booking.approve_comment 列一致）。
    - extra=forbid：禁止客户端提交 approver_id / approved_at / status 等服务端字段。
    """

    model_config = ConfigDict(extra="forbid")

    decision: str = Field(description="审批决策：APPROVE / REJECT")
    comment: str | None = Field(default=None, max_length=255, description="审批意见")

    @field_validator("decision")
    @classmethod
    def _validate_decision(cls, value: str) -> str:
        if value not in _APPROVE_DECISIONS:
            raise ValueError("decision 只能为 APPROVE 或 REJECT")
        return value


class ApproveData(BaseModel):
    """审批操作成功响应数据（S4-6）。

    与 API 契约 5.2 节对齐：返回预约 ID、变更后状态、审批人信息、审批时间与意见。
    """

    id: int
    status: str
    approver_id: int
    approver_name: str
    approved_at: str
    comment: str | None = None


class PendingBookingItem(BaseModel):
    """待审批列表项（S4-6）。

    展示 PENDING_APPROVAL 预约的核心信息与申请人必要信息（最小信息原则）。
    """

    id: int
    booking_no: str
    venue_id: int
    venue_name: str
    user_id: int
    user_name: str
    student_no: str | None = None
    start_at: str
    end_at: str
    status: str
    expected_participants: int | None = None
    activity_type: str | None = None
    has_external_participants: bool | None = None
    requested_equipment: list[str] | None = None
    matched_rules: dict | None = None
    created_at: str | None = None


class PendingListData(BaseModel):
    """待审批列表分页数据（S4-6）。"""

    items: list[PendingBookingItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


# --------------------------------------------------------------------------
# S5-1：扫码签到
# --------------------------------------------------------------------------

class CheckinRequest(BaseModel):
    """签到请求（S5-1）。

    与 API 契约 §6.1 对齐：
    - venue_id：预约对应的场地 ID（服务端校验与凭证场地、预约场地三者一致）；
    - qr_token：扫码得到的场地标识（二维码内嵌的场地唯一标识，或开发测试码）；
    - extra=forbid：禁止客户端提交 user_id / check_in_at / status 等服务端字段，
      防止绕过服务端判定。
    """

    model_config = ConfigDict(extra="forbid")

    venue_id: int = Field(ge=1, description="预约对应的场地 ID")
    qr_token: str = Field(min_length=1, max_length=128, description="扫码得到的场地标识（或开发测试码）")


class NumericCheckinRequest(BaseModel):
    """数字码签到请求（签到双通道：数字码备用入口）。

    - venue_id：预约对应的场地 ID；
    - code：数字码（仅数字，服务端校验场地归属 / 有效期 / 错误次数 / 重复使用）；
    - extra=forbid：禁止客户端提交 user_id / check_in_at / status 等服务端字段。
    """

    model_config = ConfigDict(extra="forbid")

    venue_id: int = Field(ge=1, description="预约对应的场地 ID")
    code: str = Field(min_length=1, max_length=32, description="数字码（仅数字）")


class CheckinData(BaseModel):
    """签到成功响应数据（S5-1）。

    与 API 契约 §6.1 对齐：返回预约 ID、变更后状态与服务端记录的签到时间。
    """

    id: int
    status: str
    check_in_at: str
