"""FastAPI 应用入口（第一阶段基础工程）。

当前仅装配：配置、日志、统一异常处理、健康检查路由。
业务模块（用户/场地/预约/签到/信用）在后续阶段按模块边界逐步接入。
"""
import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.admin_audit_log import router as admin_audit_log_router
from app.api.admin_bookings import router as admin_bookings_router
from app.api.admin_no_show import router as admin_no_show_router
from app.api.admin_stats import router as admin_stats_router
from app.api.admin_users import router as admin_users_router
from app.api.ai_find import router as ai_find_router
from app.api.appeals import admin_router as admin_appeals_router
from app.api.appeals import router as appeals_router
from app.api.auth import router as auth_router
from app.api.bookings import router as bookings_router
from app.api.credit import router as credit_router
from app.api.health import router as health_router
from app.api.uploads import router as uploads_router
from app.api.users import router as users_router
from app.api.venues import admin_router as venues_admin_router
from app.api.venues import router as venues_router
from app.core.codes import Code
from app.core.config import settings
from app.core.logging_conf import setup_logging
from app.core.responses import ApiError, api_error_handler, fail, ok

setup_logging(settings.app_env.upper() if settings.app_env == "production" else "INFO")
logger = logging.getLogger("app")

# 环境隔离安全校验（fail-closed）：
# 1. app_env 取值合法；2. 环境 ↔ 数据库名一致性；3. 生产环境拒绝默认弱 JWT 密钥。
settings.validate_env()
settings.validate_env_db_match()
settings.validate_jwt_secret()

app = FastAPI(
    title=settings.app_name,
    description="智约校园共享空间预约平台 API",
    version="0.1.0-phase1",
    debug=settings.debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 统一异常处理：业务异常
app.add_exception_handler(ApiError, api_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=fail(Code.VALIDATION_ERROR, "参数校验失败", {"errors": jsonable_encoder(exc.errors())}),
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = Code.UNAUTHORIZED if exc.status_code == 401 else (
        Code.FORBIDDEN if exc.status_code == 403 else
        Code.NOT_FOUND if exc.status_code == 404 else Code.BAD_REQUEST
    )
    return JSONResponse(status_code=exc.status_code, content=fail(code, str(exc.detail)))


@app.exception_handler(Exception)
async def unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error: %s", exc)
    return JSONResponse(status_code=500, content=fail(Code.INTERNAL_ERROR))


app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(venues_router, prefix="/api")
app.include_router(bookings_router, prefix="/api")
app.include_router(admin_users_router, prefix="/api")
app.include_router(admin_audit_log_router, prefix="/api")
app.include_router(admin_bookings_router, prefix="/api")
app.include_router(admin_no_show_router, prefix="/api")
app.include_router(admin_stats_router, prefix="/api")
app.include_router(venues_admin_router, prefix="/api")
app.include_router(credit_router, prefix="/api")
app.include_router(appeals_router, prefix="/api")
app.include_router(admin_appeals_router, prefix="/api")
app.include_router(uploads_router, prefix="/api")
app.include_router(ai_find_router, prefix="/api")

# 本地存储静态挂载（开发联调：让上传的图片可经 /storage 访问）。
# 生产环境切换 s3 后端后，此挂载无副作用（对象由云存储/CDN 提供）。
if settings.storage_backend == "local":
    from pathlib import Path

    _storage_dir = Path(settings.storage_local_dir).resolve()
    _storage_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/storage", StaticFiles(directory=str(_storage_dir)), name="storage")


@app.get("/")
def root() -> dict:
    return ok({"name": settings.app_name, "docs": "/docs", "health": "/api/health"})
