"""Seed 脚本环境保护（第一阶段整改：fail-closed）。

为所有 seed 脚本提供统一的环境门控，防止测试数据被意外写入正式数据库。

设计约束（参考 app/tasks/no_show.py 的 fail-closed 设计）：
- APP_ENV=production 时直接拒绝运行；
- 未显式声明允许的环境时拒绝运行；
- 保护逻辑必须在任何数据库写入之前执行；
- 输出清晰的拒绝原因。

用法（在各 seed 脚本 main() 最开头、建立数据库会话之前调用）：
    from scripts.seed_guard import require_seed_env
    require_seed_env()

允许环境：development / test（seed 是测试数据，仅允许写入开发库或测试库）。
"""
from __future__ import annotations

import os
import sys

from app.core.config import settings

# seed 数据仅允许写入这两个环境；production 永远被拒绝。
_ALLOWED_ENVS = frozenset({"development", "test"})
_ENV_DEV = "development"
_ENV_PROD = "production"


class SeedEnvError(RuntimeError):
    """seed 环境门控拒绝（fail-closed）。"""


def require_seed_env(*, env: str | None = None) -> str:
    """校验当前环境是否允许执行 seed，返回规范化后的环境名。

    拒绝条件（任一命中即抛 SeedEnvError）：
    - APP_ENV=production；
    - APP_ENV 未显式声明（例如由默认值兜底，而非来自环境变量或 .env 文件）；
    - APP_ENV 不在白名单内（未知环境）。

    必须在建立数据库会话 / 任何写操作之前调用。
    """
    current = (env or settings.app_env or "").strip().lower()

    if current == _ENV_PROD:
        raise SeedEnvError(
            "拒绝执行 seed：APP_ENV=production（正式环境）。"
            "测试数据初始化脚本禁止在正式环境运行，请检查环境配置。"
        )

    # 环境值是否被显式声明：来自环境变量 APP_ENV 或 .env 文件。
    declared = os.getenv("APP_ENV") is not None or os.getenv("ENV_FILE") is not None
    if not declared:
        # 即使 settings.app_env 落到 development，若未显式声明，也拒绝，
        # 避免「默认配置意外写入数据库」。
        raise SeedEnvError(
            "拒绝执行 seed：未显式声明目标环境（APP_ENV 未设置）。"
            "请通过环境变量 APP_ENV=development 或 APP_ENV=test 明确指定，"
            "或使用对应 .env 文件（.env / .env.test）后再运行。"
        )

    if current not in _ALLOWED_ENVS:
        raise SeedEnvError(
            f"拒绝执行 seed：APP_ENV={current!r} 不在允许列表 "
            f"{sorted(_ALLOWED_ENVS)} 内。seed 仅允许写入开发库或测试库。"
        )

    return current


def main_entrypoint() -> int:
    """供各 seed 脚本在 __main__ 中复用的统一入口包装。

    在真实 main() 之前调用；若环境不允许，打印拒绝原因并返回非零退出码，
    绝不进入任何数据库写入逻辑。
    """
    try:
        require_seed_env()
    except SeedEnvError as exc:
        print(f"[seed_guard] {exc}", file=sys.stderr)
        return 2
    return 0
