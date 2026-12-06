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
    return CODE_MESSAGES.get(code, CODE_MESSAGES[Code.UNKNOWN])
