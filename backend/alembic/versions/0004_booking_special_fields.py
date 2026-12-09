"""bookings 增加阶段四特殊预约字段与规则快照（S4-2-1）。

Revision ID: 0004_booking_special_fields
Revises: 0003_venue_special_rules
Create Date: 2026-12-09

依据《S4-1 Booking 数据模型冻结方案》§2 / §7：
- 新增 5 列，全部 nullable=True、无 server_default、无 CHECK、无外键调整；
- 不修改 0001/0002/0003，不触碰 ck_bookings_status（仍为七状态，无 EXPIRED）；
- 历史行 5 列均为 NULL，不回填、不改变原有记录。

索引决策（S4-2-1，基于真实 MySQL 26.10.0 EXPLAIN ANALYZE，详见
docs/S4-2_ACCEPTANCE_REPORT.md）：
- 计划中的 ix_bookings_status_venue_start (status, venue_id, start_at) **不创建**。
  1. 待审批列表 WHERE status='PENDING_APPROVAL' 已走 ix_bookings_status
     （实测 275 行 / cost 96.2），候选索引未被优化器选用；
  2. 空档冲突查询在收窄 start_at 下界后走既有 ix_bookings_venue_time，
     实测 0.176 ms，候选索引方案为 1.24 ms，反而更慢；
  3. 新增索引只增加预约写入的维护成本，无实际收益。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "0004_booking_special_fields"
down_revision: Union[str, None] = "0003_venue_special_rules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column("expected_participants", sa.Integer(), nullable=True, comment="预计参与人数"),
    )
    op.add_column(
        "bookings",
        sa.Column("activity_type", sa.String(length=32), nullable=True, comment="活动类型"),
    )
    op.add_column(
        "bookings",
        sa.Column(
            "has_external_participants", sa.Boolean(), nullable=True, comment="是否有校外人员"
        ),
    )
    op.add_column(
        "bookings",
        sa.Column(
            "requested_equipment", mysql.JSON(), nullable=True, comment="本次申请的特殊设备类型数组"
        ),
    )
    op.add_column(
        "bookings",
        sa.Column(
            "matched_rules", mysql.JSON(), nullable=True, comment="服务端生成的命中规则快照"
        ),
    )
    # 明确不创建 ix_bookings_status_venue_start；理由见模块 docstring。


def downgrade() -> None:
    """删除 5 列。会丢弃 matched_rules / requested_equipment 等业务数据，
    仅在确认有可恢复备份、或空数据的测试库上执行。"""
    op.drop_column("bookings", "matched_rules")
    op.drop_column("bookings", "requested_equipment")
    op.drop_column("bookings", "has_external_participants")
    op.drop_column("bookings", "activity_type")
    op.drop_column("bookings", "expected_participants")
