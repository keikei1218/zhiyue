"""Alembic 迁移环境。

数据库 URL 从应用配置（app.core.config.settings）动态读取，
敏感信息不写入迁移文件或 Git。

环境隔离（第一阶段整改）：
- 迁移目标库由「当前进程的 APP_ENV + DATABASE_URL」决定，来源是 pydantic-settings
  加载的对应 .env 文件（.env / .env.test / .env.prod）。
- 迁移前执行 fail-closed 校验：
    1. app_env 取值合法；
    2. 若开启 ENV_DB_SAFETY_CHECK，则校验 database_url 中的库名 == DB_EXPECTED_NAME，
       防止把迁移误执行到错误环境（测试环境误迁正式库 / 正式环境误迁测试库）。
- 迁移必须显式指定目标环境：通过运行前设置环境变量 APP_ENV（或使用对应
  .env 文件）来明确目标，禁止测试脚本自动切换到其他数据库。

用法（在 backend 目录下）：
    # 开发库
    alembic upgrade head
    # 测试库（需先准备 backend/.env.test 指向 zhiyue_test）
    set APP_ENV=test && alembic upgrade head        （Windows CMD）
    APP_ENV=test alembic upgrade head               （bash / macOS / Linux）
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.models import Base  # noqa: F401  # 确保所有模型已注册到 metadata

# Alembic Config 对象，提供 .ini 里的值。
config = context.config

# 迁移前环境隔离校验（fail-closed）：与 main.py 启动校验保持一致。
settings.validate_env()
settings.validate_env_db_match()

# 覆盖 sqlalchemy.url：从应用配置读取（含 mysql+pymysql 驱动与 charset）。
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 供 autogenerate 使用的目标元数据。
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """离线模式：仅生成 SQL，不连接数据库。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """在线模式：连接数据库执行迁移。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
