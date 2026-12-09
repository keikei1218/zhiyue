"""预约状态常量（与 API 契约、需求说明书 V1.2 严格一致）。

仅定义七种正式预约状态，供模型约束、业务层校验与序列化复用。
禁止新增 EXPIRED 状态，禁止审批超时规则。
"""

# 待审批：命中特殊预约判定条件的预约进入此状态。
BOOKING_STATUS_PENDING_APPROVAL = "PENDING_APPROVAL"
# 待签到：普通预约创建后的初始状态。
BOOKING_STATUS_PENDING_CHECKIN = "PENDING_CHECKIN"
# 已签到。
BOOKING_STATUS_CHECKED_IN = "CHECKED_IN"
# 已完成（正常结束 / 提前结束）。
BOOKING_STATUS_COMPLETED = "COMPLETED"
# 已取消。
BOOKING_STATUS_CANCELLED = "CANCELLED"
# 爽约。
BOOKING_STATUS_NO_SHOW = "NO_SHOW"
# 已拒绝（审批拒绝）。
BOOKING_STATUS_REJECTED = "REJECTED"

# 七种正式状态集合（用于约束与校验）。
BOOKING_STATUSES: tuple[str, ...] = (
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_CHECKED_IN,
    BOOKING_STATUS_COMPLETED,
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_NO_SHOW,
    BOOKING_STATUS_REJECTED,
)

# 仍占用时段 / 仍可能受未来维护窗口影响的活跃状态。
# 阶段三在 app/api/venues.py 内定义为 _ACTIVE_BOOKING_STATUSES；
# S4-2 起提升到此常量，供空档查询服务与维护窗口查询共用同一口径，避免两处漂移。
#
# S4-3 说明：本集合即 C-03「同场地冲突」口径，含 CHECKED_IN。
CONFLICT_BOOKING_STATUSES: tuple[str, ...] = (
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
    BOOKING_STATUS_CHECKED_IN,
)

# 兼容既有引用（S4-2 空档查询 / 维护窗口）：与冲突口径完全一致，不另立一套语义。
ACTIVE_BOOKING_STATUSES: tuple[str, ...] = CONFLICT_BOOKING_STATUSES

# C-12「同时有效预约数」口径：只统计待审批与待签到，其他状态（含 CHECKED_IN）不计入。
# 与上面冲突集合刻意分开，原因见业务规则卡 C-12 与 C-03 的状态定义差异。
QUOTA_BOOKING_STATUSES: tuple[str, ...] = (
    BOOKING_STATUS_PENDING_APPROVAL,
    BOOKING_STATUS_PENDING_CHECKIN,
)
