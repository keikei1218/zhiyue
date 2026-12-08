"""统一响应结构与业务异常。

所有 API 返回统一信封：{"code": int, "message": str, "data": T | None}
前端据此统一处理；HTTP 状态码与业务 code 同时维护：
- 认证失败 401 -> code 20001
- 越权 403   -> code 20003
"""
from typing import Any, Generic, TypeVar

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.codes import Code, message_of

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: int = 0
    message: str = "success"
    data: T | None = None


def ok(data: Any = None, message: str = "success") -> dict[str, Any]:
    return {"code": int(Code.OK), "message": message, "data": data}


def fail(code: int, message: str | None = None, data: Any = None) -> dict[str, Any]:
    return {
        "code": int(code),
        "message": message or message_of(code),
        "data": data,
    }


class ApiError(Exception):
    """业务异常：由全局异常处理器转换为统一响应。"""

    def __init__(
        self,
        code: int,
        message: str | None = None,
        http_status: int = 400,
        data: Any = None,
    ) -> None:
        self.code = int(code)
        self.message = message or message_of(code)
        self.http_status = http_status
        self.data = data
        super().__init__(self.message)


def unauthorized(message: str | None = None) -> ApiError:
    return ApiError(Code.UNAUTHORIZED, message, http_status=401)


def forbidden(message: str | None = None) -> ApiError:
    return ApiError(Code.FORBIDDEN, message, http_status=403)


async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.http_status,
        content=fail(exc.code, exc.message, exc.data),
    )
