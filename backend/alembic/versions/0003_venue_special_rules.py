"""创建 venue_special_rules 表（特殊预约条件）。

Revision ID: 0003_venue_special_rules
Revises: 0002_venue_fields
Create Date: 2026-12-08

阶段三 S3-5（特殊预约条件管理）：
- 每个场地可配置多项特殊预约条件，按 rule_type 区分。
- rule_type 仅限四种：PARTICIPANTS_THRESHOLD / ACTIVITY_TYPE /
  EXTERNAL_PARTICIPANTS / SPECIAL_EQUIPMENT。
- 同一场地同一 rule_type 唯一（唯一约束 venue_id + rule_type）。
- config 为 JSON，存储对应类型的结构化配置。
- 不修改 0001_initial.py 与 0002_venue_fields.py。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "0003_venue_special_rules"
down_revision: Union[str, None] = "0002_venue_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "venue_special_rules",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="规则记录 ID"),
        sa.Column(
            "venue_id",
            sa.Integer(),
            sa.ForeignKey("venues.id", ondelete="CASCADE"),
            nullable=False,
            comment="对应场地 ID",
        ),
        sa.Column("rule_type", sa.String(32), nullable=False, comment="规则类型"),
        sa.Column(
            "is_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("1"),
            comment="是否启用",
        ),
        sa.Column("config", mysql.JSON(), nullable=False, comment="结构化配置"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
            comment="创建时间",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
            comment="更新时间",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("venue_id", "rule_type", name="uq_venue_special_rule_type"),
    )
    op.create_index("ix_venue_special_rules_venue_id", "venue_special_rules", ["venue_id"])


def downgrade() -> None:
    op.drop_index("ix_venue_special_rules_venue_id", table_name="venue_special_rules")
    op.drop_table("venue_special_rules")
