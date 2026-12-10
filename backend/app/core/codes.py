"""统一错误码。

规范：业务规则卡 V1.1 与需求说明书 V1.2 是唯一规则来源。
本文件只定义“传输层/系统层”错误码，不定义任何业务参数；
业务错误码在后续业务模块中按模块号段扩展，禁止在此擅自变更业务规则。

号段约定：
- 0      成功
- 1xxxx  通用请求/系统错误
- 2xxxx  认证与权限（对应 401 / 403）
- 9xxxx  未分类/保留
"""
from enum import IntEnum


class Code(IntEnum):
    OK = 0

    # 通用 1xxxx
    BAD_REQUEST = 10001
    VALIDATION_ERROR = 10002
    NOT_FOUND = 10004
    METHOD_NOT_ALLOWED = 10005
    INTERNAL_ERROR = 10500

    # 认证与权限 2xxxx
    UNAUTHORIZED = 20001        # 未登录 -> HTTP 401
    FORBIDDEN = 20003           # 越权/数据范围外 -> HTTP 403
    TOKEN_INVALID = 20401
    TOKEN_EXPIRED = 20402

    # 保留 9xxxx
    UNKNOWN = 90000


# 业务层错误码（3xxxx）：与 API 契约 12.2 节对齐。
# 说明：字符串标识仅作为代码常量名与文档可读名，实际返回给前端的是整数 code。
BUSINESS_CODES: dict[str, int] = {
    # 预约相关
    "TIME_GRANULARITY_INVALID": 30001,
    "DURATION_TOO_SHORT": 30002,
    "DURATION_EXCEEDED": 30003,
    "SLOT_CONFLICT": 30004,
    "WINDOW_EXCEEDED": 30005,
    "TIME_IN_PAST": 30006,
    "VENUE_UNAVAILABLE": 30007,
    "CROSS_DAY_NOT_ALLOWED": 30008,
    "TIME_INVALID": 30009,
    "ACTIVE_BOOKING_LIMIT": 30010,
    "STATE_INVALID": 30011,
    # 认证相关
    "AUTH_CREDENTIALS_INVALID": 30012,
    # 签到相关
    "QR_VENUE_MISMATCH": 30013,
    "CHECKIN_TOO_EARLY": 30014,
    "CHECKIN_TOO_LATE": 30015,
    # S4-3 预约创建（30017 保留：信用停权检查不在本阶段实现）
    "CAPACITY_EXCEEDED": 30016,
    "RULE_INPUT_INVALID": 30018,
    # S6-2 停权拦截与申诉相关
    "SUSPENDED": 30019,
    "APPEAL_ALREADY_EXISTS": 30020,
    "APPEAL_NOT_ALLOWED": 30021,
    "APPEAL_EXPIRED": 30022,
    "APPEAL_STATE_INVALID": 30023,
}

# 业务错误码常量（便于代码引用，数值与 BUSINESS_CODES 保持一致）。
AUTH_CREDENTIALS_INVALID = BUSINESS_CODES["AUTH_CREDENTIALS_INVALID"]  # 30012

# 业务错误码消息（与契约 12.2 表对齐）。
BUSINESS_MESSAGES: dict[int, str] = {
    30001: "时段不满足 30 分钟刻度",
    30002: "时长不足 30 分钟",
    30003: "时长超过 120 分钟",
    30004: "时段冲突",
    30005: "超出 72 小时提前预约窗口",
    30006: "预约开始时间早于当前",
    30007: "场地维护/停用",
    30008: "跨天预约",
    30009: "时间非法",
    30010: "有效预约超上限",
    30011: "预约状态不允许该操作",
    30012: "账号或密码错误",
    30013: "二维码场地与预约不匹配",
    30014: "提前签到（早于开始前 10 分钟）",
    30015: "超时签到（晚于开始后 20 分钟）",
    30016: "参与人数超过场地容量",
    30018: "特殊预约入参不合法",
    30019: "账号处于停权期，无法预约",
    30020: "该爽约已提交过申诉",
    30021: "当前记录不允许申诉",
    30022: "已超过申诉期限",
    30023: "申诉状态不允许该操作",
}


CODE_MESSAGES: dict[int, str] = {
    Code.OK: "success",
    Code.BAD_REQUEST: "请求参数错误",
    Code.VALIDATION_ERROR: "参数校验失败",
    Code.NOT_FOUND: "资源不存在",
    Code.METHOD_NOT_ALLOWED: "请求方法不允许",
    Code.INTERNAL_ERROR: "服务器内部错误",
    Code.UNAUTHORIZED: "未登录或登录态失效",
    Code.FORBIDDEN: "无权限访问该资源",
    Code.TOKEN_INVALID: "令牌无效",
    Code.TOKEN_EXPIRED: "令牌已过期",
    Code.UNKNOWN: "未知错误",
}


def message_of(code: int) -> str:
    return CODE_MESSAGES.get(code) or BUSINESS_MESSAGES.get(code, CODE_MESSAGES[Code.UNKNOWN])
