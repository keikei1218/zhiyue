"""给 venues 表增加阶段七场地展示字段与发布状态。

Revision ID: 0007_venue_productization
Revises: 0006_venue_qr_credential_guard
Create Date: 2026-12-11

阶段七「场地数据可读性 + 学生端产品化」：
在既有 Venue 模型上扩展用户可读展示字段，不另建平行场地体系，
不修改 0001~0006 任何历史迁移。

新增列（全部可空，历史测试场地不回填、不冒充真实资料）：
- display_name        用户可读场地名称（NULL 时学生端回退 name）
- category            受控场地分类（STUDY_ROOM/GROUP_ROOM/ACTIVITY_ROOM/CLASSROOM/OTHER）
- building            建筑/区域名称
- floor               楼层
- room_label          房间号/位置标识
- equipment           已配备设备（JSON 数组）
- image_url           场地图片 URL
- publication_status  发布状态（DRAFT/PUBLISHED/DISABLED）
- source              数据来源（OFFICIAL/DEMO/LEGACY）

数据保护：
- 现有 103 个历史测试场地：publication_status 一律回填为 DRAFT，
  source 回填为 LEGACY，保证其不进入学生端公开列表，历史数据零改写。
- 不回填 display_name/category/building/floor/room_label/equipment/image_url，
  避免给历史场地编造名称、分类或图片。

回滚：
downgrade 删除上述 9 列，回到 0006 的 DDL 状态；历史行从未被改写，无损。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_venue_productization"
down_revision: Union[str, None] = "0006_venue_qr_credential_guard"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "venues"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("display_name", sa.String(length=100), nullable=True, comment="用户可读场地名称（空则回退 name）"))
    op.add_column(_TABLE, sa.Column("category", sa.String(length=32), nullable=True, comment="场地分类（受控枚举）"))
    op.add_column(_TABLE, sa.Column("building", sa.String(length=100), nullable=True, comment="建筑/区域名称"))
    op.add_column(_TABLE, sa.Column("floor", sa.String(length=32), nullable=True, comment="楼层"))
    op.add_column(_TABLE, sa.Column("room_label", sa.String(length=64), nullable=True, comment="房间号/位置标识"))
    op.add_column(_TABLE, sa.Column("equipment", sa.JSON(), nullable=True, comment="已配备设备（数组）"))
    op.add_column(_TABLE, sa.Column("image_url", sa.String(length=500), nullable=True, comment="场地图片 URL"))
    op.add_column(
        _TABLE,
        sa.Column(
            "publication_status",
            sa.String(length=16),
            nullable=False,
            server_default="DRAFT",
            comment="发布状态：DRAFT/PUBLISHED/DISABLED",
        ),
    )
    op.add_column(
        _TABLE,
        sa.Column(
            "source",
            sa.String(length=16),
            nullable=False,
            server_default="LEGACY",
            comment="数据来源：OFFICIAL/DEMO/LEGACY",
        ),
    )

    # 历史测试场地：显式归类为 LEGACY + DRAFT，保证不进入学生端公开列表。
    op.execute(
        sa.text(
            "UPDATE venues SET publication_status = 'DRAFT', source = 'LEGACY' "
            "WHERE publication_status IS NULL OR source IS NULL"
        )
    )

    # 检索索引：学生端公开列表 / 管理端筛选常用。
    op.create_index("ix_venues_publication", _TABLE, ["publication_status", "status"], unique=False)
    op.create_index("ix_venues_category", _TABLE, ["category"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_venues_category", table_name=_TABLE)
    op.drop_index("ix_venues_publication", table_name=_TABLE)
    op.drop_column(_TABLE, "source")
    op.drop_column(_TABLE, "publication_status")
    op.drop_column(_TABLE, "image_url")
    op.drop_column(_TABLE, "equipment")
    op.drop_column(_TABLE, "room_label")
    op.drop_column(_TABLE, "floor")
    op.drop_column(_TABLE, "building")
    op.drop_column(_TABLE, "category")
    op.drop_column(_TABLE, "display_name")
