"""新建场地数字码签到凭证表（签到双通道：数字码备用入口）。

Revision ID: 0009_venue_numeric_code
Revises: 0008_checkin_photo
Create Date: 2026-12-17

依据产品需求「数字码签到」备用方式：
- 数字码是二维码签到之外的可靠备用签到方式，与二维码共用同一套后端
  签到状态转换逻辑；
- 新增 venue_numeric_codes 表，绑定具体 venue，支持：
  - 有效期（expires_at，NULL=不过期）；
  - 错误次数限制（max_attempts + failed_attempts）；
  - 重复使用限制（used_at 一次性消费）；
- 不修改 0001~0008，不触碰既有业务表与签到状态机。

数据保护：
- 全新表，无历史数据迁移；
- 数字码由服务端/管理端/种子工具签发，不硬编码固定万能码。

回滚说明：downgrade 删除本表；该表仅存数字码签到凭证，非核心预约/积分数据，
删除不影响既有预约、积分、审计历史与二维码签到凭证。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_venue_numeric_code"
down_revision: Union[str, None] = "0008_checkin_photo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "venue_numeric_codes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "venue_id",
            sa.Integer(),
            nullable=False,
            comment="绑定场地 ID",
        ),
        sa.Column(
            "code",
            sa.String(length=32),
            nullable=False,
            comment="数字码（仅数字）",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("1"),
            comment="是否有效（撤销即 False）",
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(),
            nullable=True,
            comment="过期时间，NULL=不过期",
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            nullable=True,
            comment="最大错误次数（NULL=不限）",
        ),
        sa.Column(
            "failed_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
            comment="已累计错误次数",
        ),
        sa.Column(
            "used_at",
            sa.DateTime(),
            nullable=True,
            comment="已使用时间（非空=已消费，不可重复）",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
            comment="创建时间",
        ),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_venue_numeric_codes_code"),
    )
    op.create_index(
        "ix_venue_numeric_codes_venue_id", "venue_numeric_codes", ["venue_id"]
    )
    op.create_index(
        "ix_venue_numeric_codes_code", "venue_numeric_codes", ["code"]
    )
    op.create_index(
        "ix_venue_numeric_venue_active", "venue_numeric_codes", ["venue_id", "is_active"]
    )
    op.create_index(
        "ix_venue_numeric_lookup", "venue_numeric_codes", ["venue_id", "is_active", "expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_venue_numeric_lookup", table_name="venue_numeric_codes")
    op.drop_index("ix_venue_numeric_venue_active", table_name="venue_numeric_codes")
    op.drop_index("ix_venue_numeric_codes_code", table_name="venue_numeric_codes")
    op.drop_index("ix_venue_numeric_codes_venue_id", table_name="venue_numeric_codes")
    op.drop_table("venue_numeric_codes")
