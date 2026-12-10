"""新建场地二维码签到凭证表（S5-1）。

Revision ID: 0005_venue_qr_credential
Revises: 0004_booking_special_fields
Create Date: 2026-12-10

依据《阶段五详细实施计划》§4「二维码/测试码方案与安全要求」：
- 凭证必须由服务端签发/管理，绑定具体 venue，不可预测，支持过期与撤销；
- 新增 venue_qr_credentials 表，含 token（唯一、不可预测）、mode、
  is_active（撤销）、expires_at（过期）；
- 不修改 0001~0004，不触碰既有业务表。

回滚说明：downgrade 删除本表；该表仅存签到凭证，非核心预约/积分数据，
删除只影响签到凭证，不影响既有预约、积分、审计历史记录。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005_venue_qr_credential"
down_revision: Union[str, None] = "0004_booking_special_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "venue_qr_credentials",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "venue_id",
            sa.Integer(),
            nullable=False,
            comment="绑定场地 ID",
        ),
        sa.Column(
            "token",
            sa.String(length=128),
            nullable=False,
            comment="凭证令牌（不可预测）",
        ),
        sa.Column(
            "mode",
            sa.String(length=16),
            nullable=False,
            server_default="production",
            comment="凭证模式",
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
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
            comment="创建时间",
        ),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token", name="uq_venue_qr_credentials_token"),
    )
    op.create_index(
        "ix_venue_qr_credentials_venue_id", "venue_qr_credentials", ["venue_id"]
    )
    op.create_index(
        "ix_venue_qr_credentials_token", "venue_qr_credentials", ["token"]
    )
    op.create_index(
        "ix_venue_qr_venue_active", "venue_qr_credentials", ["venue_id", "is_active"]
    )


def downgrade() -> None:
    op.drop_index("ix_venue_qr_venue_active", table_name="venue_qr_credentials")
    op.drop_index("ix_venue_qr_credentials_token", table_name="venue_qr_credentials")
    op.drop_index("ix_venue_qr_credentials_venue_id", table_name="venue_qr_credentials")
    op.drop_table("venue_qr_credentials")
