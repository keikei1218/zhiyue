"""给 venues 表增加 capacity 与 description 字段。

Revision ID: 0002_venue_fields
Revises: 0001_initial
Create Date: 2026-12-08

阶段三 S3-2（场地管理）：
- capacity：Integer，可空，NULL 表示未配置（非无限容量）；非空时必须大于 0（应用层校验）。
- description：Text，可空。
- 不修改已执行的 0001_initial.py；保护现有 DEV 场地记录（新字段为 NULL，不编造容量）。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_venue_fields"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "venues",
        sa.Column("capacity", sa.Integer(), nullable=True, comment="容量（可空，空=未配置）"),
    )
    op.add_column(
        "venues",
        sa.Column("description", sa.Text(), nullable=True, comment="场地描述"),
    )


def downgrade() -> None:
    op.drop_column("venues", "description")
    op.drop_column("venues", "capacity")
