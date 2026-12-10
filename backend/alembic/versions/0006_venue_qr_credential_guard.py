"""签到凭证服务端门控加固（S5-1-A）。

Revision ID: 0006_venue_qr_credential_guard
Revises: 0005_venue_qr_credential
Create Date: 2026-12-10

背景
----
0005 已持久化 ``mode``（NOT NULL），但带 ``server_default='production'``，
且 ORM 侧也有 ``default='production'``。这意味着任何「未显式写 mode」的
INSERT 都会被静默当成正式场地凭证 —— 仅凭「库里存在一个 token」就能当作
正式二维码，不符合 fail-closed 要求。同时 0005 之前已有的凭证没有可核验的
签发来源，无法区分「工具显式签发」与「来源不明的历史行」。

本迁移（不修改 0001~0005 任何历史迁移）：
1. 新增 ``issuance`` 列，所有 0006 之前的既有行统一回填为 ``legacy``
   （来源不明、fail-closed 分类），**不改写其 mode、不把旧凭证标记为正式凭证**；
2. 回填后立刻移除 ``issuance`` 的 DEFAULT，并移除 ``mode`` 的 DEFAULT
   （``server_default='production'``），今后 INSERT 必须显式给出两者；
3. 增加 ``(venue_id, mode, is_active)`` 检索索引。

服务端 ``services/qr_credential.validate_credential`` 只信任
``issuance='seed_tool'`` 且 ``mode`` 在白名单内的凭证。

现有凭证是否需要重新生成
------------------------
**需要。** 0006 执行后所有存量凭证（当前真实库为 1 条 development 测试码）
都是 ``legacy``，会被服务端拒绝。必须由
``scripts/seed_venue_qr.py`` 在 development/test 环境重新签发，
新行显式写入 ``mode`` 与 ``issuance='seed_tool'``。
本迁移不删除、不启用、不升级任何旧凭证。

回滚
----
downgrade 删除索引、恢复 ``mode`` 的 ``server_default='production'``
（回到 0005 的 DDL 状态）并删除 ``issuance`` 列。由于旧行的 mode 从未被
改写，回滚是**无损**的；但回滚后门控缺失，必须重新执行 upgrade。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_venue_qr_credential_guard"
down_revision: Union[str, None] = "0005_venue_qr_credential"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "venue_qr_credentials"


def upgrade() -> None:
    # 1) 新增签发来源列，DDL 级默认值只用于「回填既有行」，随后立刻移除。
    op.add_column(
        _TABLE,
        sa.Column(
            "issuance",
            sa.String(length=24),
            nullable=False,
            server_default="legacy",
            comment="签发来源：seed_tool=本项目签发工具 / legacy=历史来源不明（一律拒绝）",
        ),
    )
    # 2) 显式 fail-closed 分类：所有既有凭证一律标为 legacy，不改写 mode。
    #    任何 mode 不在白名单内的历史行同样保持 legacy 且不会被自动升级。
    op.execute(
        sa.text(
            "UPDATE venue_qr_credentials SET issuance = 'legacy' "
            "WHERE issuance IS NULL OR issuance NOT IN ('seed_tool', 'legacy')"
        )
    )
    # 3) 移除隐式默认值：今后任何写入都必须显式给出 issuance 与 mode。
    op.alter_column(
        _TABLE, "issuance", server_default=None,
        existing_type=sa.String(length=24), existing_nullable=False,
    )
    op.alter_column(
        _TABLE, "mode", server_default=None,
        existing_type=sa.String(length=16), existing_nullable=False,
    )
    # 4) 检索索引。
    op.create_index(
        "ix_venue_qr_venue_mode_active", _TABLE,
        ["venue_id", "mode", "is_active"], unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_venue_qr_venue_mode_active", table_name=_TABLE)
    op.alter_column(
        _TABLE, "mode", server_default="production",
        existing_type=sa.String(length=16), existing_nullable=False,
    )
    op.drop_column(_TABLE, "issuance")
