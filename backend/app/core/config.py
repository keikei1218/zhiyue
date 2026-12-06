"""应用配置：从环境变量 / .env 读取，提供默认值便于无数据库时启动。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "智约"
    app_env: str = "development"
    debug: bool = True

    # 数据库：真实 MySQL 8 接入结构。第一阶段不安装数据库，
    # 仅提供连接配置；未配置时使用占位值，启动时不得强制连接。
    database_url: str = "mysql+pymysql://zhiyue:change_me@localhost:3306/zhiyue?charset=utf8mb4"
    db_echo: bool = False
    # 数据库是否就绪：默认 False。只有安装 MySQL 8、建库并执行迁移后，
    # 才通过环境变量 DB_READY=true 显式开启真实连接。
    db_ready: bool = False

    jwt_secret: str = "change_me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
