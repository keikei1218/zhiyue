"""健康检查：验证应用可启动，报告数据库接入状态（第一阶段不强制连接）。"""
from fastapi import APIRouter

from app.core.config import settings
from app.core.database import check_database_connection
from app.core.responses import ok

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    db_ok, db_detail = check_database_connection()
    return ok({
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "database": {
            "available": db_ok,
            "detail": db_detail,
        },
    })
