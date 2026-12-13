"""应用配置：从环境变量 / .env 读取，提供默认值便于无数据库时启动。"""
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 后端目录（backend/），所有环境变量文件都固定在此目录，不依赖进程 CWD。
_BACKEND_DIR = Path(__file__).resolve().parents[2]

# 环境变量文件选择（第一阶段整改：DEV / TEST / PROD 三层隔离）：
# 1. 显式 ENV_FILE 环境变量优先（如 ENV_FILE=.env.test）；
# 2. 否则按 APP_ENV 自动匹配 .env.<env>（development→.env，test→.env.test，
#    production→.env.prod）；
# 3. 兜底 .env。
# 这样 TEST / PROD 拥有独立连接配置，不会继承开发环境配置。
def _resolve_env_file() -> str:
    explicit = os.getenv("ENV_FILE")
    if explicit:
        return str(_BACKEND_DIR / explicit) if not Path(explicit).is_absolute() else explicit
    app_env = os.getenv("APP_ENV", "").strip().lower()
    if app_env in ("test", "production"):
        return str(_BACKEND_DIR / f".env.{app_env}")
    return str(_BACKEND_DIR / ".env")


_ENV_FILE = _resolve_env_file()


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

    # =====================================================================
    # 环境隔离（第一阶段整改）：DEV / TEST / PROD 三层隔离。
    # ---------------------------------------------------------------------
    # app_env 取值约定：
    #   development  → 本地开发库（默认 zhiyue）
    #   test         → 独立测试库（zhiyue_test），运行 pytest 必须显式指定
    #   production   → 云端正式库（未部署前禁止误用）
    #
    # 每个环境拥有独立的数据库连接配置（database_url 由对应 .env 文件注入）：
    #   development → backend/.env
    #   test        → backend/.env.test
    #   production  → backend/.env.prod（云端注入，不落盘）
    #
    # 以下三个字段用于「环境与数据库名一致性」硬校验，防止误连：
    #   db_expected_name       当前环境应当连接的库名
    #   env_db_safety_check    是否启用「环境 ↔ 数据库名」强校验（fail-closed）
    # =====================================================================
    db_expected_name: str = ""  # 期望数据库名；留空表示不强制校验库名
    env_db_safety_check: bool = False  # 环境↔库名强校验开关

    jwt_secret: str = "change_me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    cors_origins: str = "http://localhost:5173"

    # 对象存储（阶段七 7-E）：默认 local（本地磁盘，开发联调）；
    # 生产切换为 s3（AWS S3 兼容协议），密钥仅从环境变量读取，不写代码。
    storage_backend: str = "local"  # local | s3
    storage_local_dir: str = "./storage"  # local 后端存储根目录
    storage_base_url: str = "/storage"  # 对象访问 URL 前缀（由静态挂载或 CDN 提供）
    s3_endpoint_url: str = ""  # S3 兼容 endpoint（如 https://cos.xxx.myqcloud.com）
    s3_bucket: str = ""  # 存储桶名
    s3_region: str = ""  # 区域
    s3_access_key_id: str = ""  # Access Key（仅环境变量）
    s3_secret_access_key: str = ""  # Secret Key（仅环境变量）

    # AI 找位（阶段七 7-D）：密钥仅从环境变量读取，不写代码/Git。
    # ai_provider: openai 兼容协议（DeepSeek/Moonshot/Qwen/OpenAI 等）。
    ai_provider: str = ""  # 留空 = 未配置，走降级规则解析
    ai_base_url: str = ""  # 兼容 openai 的 base_url（如 https://api.deepseek.com/v1）
    ai_api_key: str = ""  # API Key（仅环境变量）
    ai_model: str = ""  # 模型名（如 deepseek-chat）
    ai_timeout_seconds: int = 15  # 模型调用超时

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    # 合法的 app_env 取值（fail-closed 白名单）。
    _KNOWN_ENVS = ("development", "test", "production")

    def validate_env(self) -> None:
        """校验 app_env 取值合法（fail-closed）。

        未知环境值直接抛错，避免通过拼写错误或占位值绕过环境隔离逻辑。
        """
        if self.app_env not in self._KNOWN_ENVS:
            raise RuntimeError(
                f"非法 APP_ENV={self.app_env!r}。"
                f"仅允许 {', '.join(self._KNOWN_ENVS)} 之一；"
                "请通过对应 .env 文件显式配置（.env / .env.test / .env.prod）。"
            )

    def _db_name_from_url(self) -> str:
        """从 database_url 解析库名（仅用于安全校验，不暴露凭据）。"""
        try:
            from sqlalchemy.engine import make_url

            url = make_url(self.database_url)
            return (url.database or "").split("?")[0]
        except Exception:  # noqa: BLE001 - 解析失败交由调用方决定是否 fail-closed
            return ""

    def validate_env_db_match(self) -> None:
        """环境 ↔ 数据库名一致性硬校验（fail-closed）。

        触发条件：env_db_safety_check=true 且 db_expected_name 非空。
        - TEST 环境连接了非 zhiyue_test 库 → 拒绝；
        - PROD 环境连接了 zhiyue_test / zhiyue（开发库）→ 拒绝；
        从源头上防止「测试环境误连正式库」和「正式环境误连测试库」。

        注意：仅在 db_ready 为 true（真实连接）时才强制，避免无数据库阶段误伤。
        """
        if not self.env_db_safety_check:
            return
        if not self.db_ready:
            return
        expected = (self.db_expected_name or "").strip()
        if not expected:
            return

        actual = self._db_name_from_url()
        if actual and actual != expected:
            raise RuntimeError(
                f"环境 {self.app_env!r} 期望连接数据库 {expected!r}，"
                f"但当前 database_url 指向 {actual!r}。"
                "已拒绝启动（fail-closed），请检查对应环境变量文件，"
                "防止测试环境误连正式库或正式环境误连测试库。"
            )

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
