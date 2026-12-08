"""数据库接入结构（真实 MySQL 8，非 Mock）。

设计约束：
- 本模块只提供 SQLAlchemy 的真实连接结构，不提供任何假数据实现。
- Engine 采用延迟创建（lazy）：导入本模块或启动应用时不会连接数据库；
  只有首次调用 get_engine()/get_db() 时才尝试连接。
- 第一阶段尚未安装 MySQL，因此启动与健康检查不依赖数据库可用；
  真实数据库接入在 DB_READY 之前不得用于业务功能。

“第一阶段 Mock 范围”仅允许出现在前端联调层，禁止在本模块或后端业务层
用静态数据冒充真实数据库功能。
"""
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# 数据库是否已就绪：从配置读取（settings.db_ready），默认 False。
# 待安装 MySQL 8、建库并执行迁移后，通过环境变量 DB_READY=true 显式开启。
# 禁止在本模块回退到 SQLite 或 Mock 数据。
DB_READY: bool = settings.db_ready

_engine: Engine | None = None
_SessionFactory: sessionmaker[Session] | None = None


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""
    pass


def get_engine() -> Engine:
    """延迟创建并返回 Engine。首次调用时才真正建立连接配置。"""
    global _engine
    if _engine is None:
        connect_args: dict[str, Any] = {}
        _engine = create_engine(
            settings.database_url,
            echo=settings.db_echo,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SessionFactory


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：提供数据库会话，用毕关闭。"""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_connection() -> tuple[bool, str]:
    """探测数据库连通性，返回 (是否可用, 说明)。

    该检查是显式的、非启动必需的：健康检查端点可选择调用它来报告状态，
    但不会因为它失败而阻止应用启动。
    """
    if not DB_READY:
        return False, "database_not_enabled_in_phase1"
    try:
        with get_engine().connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True, "ok"
    except Exception as exc:  # noqa: BLE001 - 此处只报告，不抛出
        return False, f"connection_failed: {type(exc).__name__}"
