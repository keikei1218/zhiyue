"""给 booking_checkins 表增加签到照片对象 key 字段。

Revision ID: 0008_checkin_photo
Revises: 0007_venue_productization
Create Date: 2026-12-13

阶段八「COS 对象存储接入」：签到照片私有存储。
在 booking_checkins 表新增可空 photo_key 列，仅保存对象 key（不保存二进制），
真实文件由对象存储服务（local / s3）承载。

数据保护：
- 新增列可空，历史签到记录不回填、不伪造照片；
- 签到照片不改变签到业务规则（状态机 / 时间窗口 / 凭证校验不变），
  仅作为签到后的可选补充材料。

回滚：
downgrade 删除 photo_key 列，回到 0007 的 DDL 状态，无损。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_checkin_photo"
down_revision: Union[str, None] = "0007_venue_productization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "booking_checkins"


def upgrade() -> None:
    op.add_column(
        _TABLE,
        sa.Column(
            "photo_key",
            sa.String(length=500),
            nullable=True,
            comment="签到照片对象 key（私有存储）",
        ),
    )


def downgrade() -> None:
    op.drop_column(_TABLE, "photo_key")
