"""应用配置：从环境变量 / .env 读取，提供默认值便于无数据库时启动。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# .env 固定解析到 backend/.env（不依赖进程当前工作目录）。
# S5-2：NO_SHOW worker 由项目根目录的 BAT / systemd 启动时 CWD 不是 backend，
# 相对 ".env" 会漏读 DB_READY / DATABASE_URL，导致 worker 连不上真实 MySQL。
_ENV_FILE = str(Path(__file__).resolve().parents[2] / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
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

    def validate_jwt_secret(self) -> None:
        """生产环境安全防线：拒绝使用默认弱密钥。

        - 仅在生产环境（app_env == "production"）强制校验；
        - 开发环境允许占位值，便于无配置启动联调。
        若生产环境仍使用默认弱密钥（change_me 或长度 < 32 字节），
        抛出 RuntimeError 阻止启动，避免弱默认值流入正式环境。
        """
        if self.app_env != "production":
            return
        if self.jwt_secret == "change_me" or len(self.jwt_secret.encode("utf-8")) < 32:
            raise RuntimeError(
                "生产环境必须通过环境变量 JWT_SECRET 配置强随机密钥（>= 32 字节），"
                "禁止使用默认占位值 change_me。"
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
