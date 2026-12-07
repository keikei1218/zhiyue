"""初始数据库迁移：创建全部核心表。

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-07

本迁移手写生成（当前环境未安装 MySQL，无法用 autogenerate），
与 backend/app/models 下的 ORM 模型保持一一对应。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 学院
    op.create_table(
        "colleges",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False, comment="学院名称"),
        sa.Column("code", sa.String(length=32), nullable=False, comment="学院编码"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("code"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )

    # 用户
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_no", sa.String(length=32), nullable=True, comment="学号（学生唯一）"),
        sa.Column("name", sa.String(length=50), nullable=False, comment="姓名"),
        sa.Column("password_hash", sa.String(length=255), nullable=True, comment="密码哈希"),
        sa.Column("phone", sa.String(length=20), nullable=True, comment="手机号（脱敏展示）"),
        sa.Column("college_id", sa.Integer(), nullable=True, comment="所属学院"),
        sa.Column("is_active", sa.Boolean(), nullable=False, comment="账号是否启用"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_no"),
        sa.UniqueConstraint("phone"),
        sa.ForeignKeyConstraint(["college_id"], ["colleges.id"], ondelete="SET NULL"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_users_student_no", "users", ["student_no"])
    op.create_index("ix_users_phone", "users", ["phone"])
    op.create_index("ix_users_college_id", "users", ["college_id"])

    # 场地
    op.create_table(
        "venues",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False, comment="场地名称"),
        sa.Column("location", sa.String(length=200), nullable=True, comment="位置"),
        sa.Column("status", sa.String(length=16), nullable=False, comment="状态：ENABLED/DISABLED"),
        sa.Column("college_id", sa.Integer(), nullable=True, comment="所属学院"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["college_id"], ["colleges.id"], ondelete="SET NULL"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_venues_college_id", "venues", ["college_id"])

    # 用户-角色关联
    op.create_table(
        "user_roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="用户 ID"),
        sa.Column("role", sa.String(length=32), nullable=False, comment="角色：STUDENT/VENUE_ADMIN/COLLEGE_ADMIN"),
        sa.Column("venue_id", sa.Integer(), nullable=True, comment="授权场地（仅场地管理员）"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "role", "venue_id", name="uq_user_role_venue"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"])
    op.create_index("ix_user_roles_role", "user_roles", ["role"])
    op.create_index("ix_user_roles_venue_id", "user_roles", ["venue_id"])

    # 场地开放时间
    op.create_table(
        "venue_hours",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=False, comment="场地 ID"),
        sa.Column("weekday", sa.Integer(), nullable=True, comment="星期 0-6，空=每天"),
        sa.Column("open_time", sa.Time(), nullable=False, comment="开放开始时间"),
        sa.Column("close_time", sa.Time(), nullable=False, comment="开放结束时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_venue_hours_venue_id", "venue_hours", ["venue_id"])

    # 场地维护时段
    op.create_table(
        "venue_maintenance",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=False, comment="场地 ID"),
        sa.Column("start_at", sa.DateTime(), nullable=False, comment="维护开始时间"),
        sa.Column("end_at", sa.DateTime(), nullable=False, comment="维护结束时间"),
        sa.Column("reason", sa.String(length=255), nullable=True, comment="维护原因"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_venue_maintenance_venue_id", "venue_maintenance", ["venue_id"])

    # 预约
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("booking_no", sa.String(length=32), nullable=False, comment="预约编号（业务唯一）"),
        sa.Column("venue_id", sa.Integer(), nullable=False, comment="场地 ID"),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="预约人 ID"),
        sa.Column("start_at", sa.DateTime(), nullable=False, comment="预约开始时间"),
        sa.Column("end_at", sa.DateTime(), nullable=False, comment="预约结束时间"),
        sa.Column("status", sa.String(length=32), nullable=False, comment="七种状态之一，创建时由业务层显式传入"),
        sa.Column("check_in_at", sa.DateTime(), nullable=True, comment="实际签到时间"),
        sa.Column("actual_end_at", sa.DateTime(), nullable=True, comment="实际结束时间"),
        sa.Column("credit_deduction", sa.Integer(), nullable=True, comment="本次取消/爽约扣分"),
        sa.Column("approved_by", sa.Integer(), nullable=True, comment="审批人 ID"),
        sa.Column("approved_at", sa.DateTime(), nullable=True, comment="审批时间"),
        sa.Column("approve_comment", sa.String(length=255), nullable=True, comment="审批意见"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_no"),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL','PENDING_CHECKIN','CHECKED_IN',"
            "'COMPLETED','CANCELLED','NO_SHOW','REJECTED')",
            name="ck_bookings_status",
        ),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_bookings_booking_no", "bookings", ["booking_no"])
    op.create_index("ix_bookings_venue_id", "bookings", ["venue_id"])
    op.create_index("ix_bookings_user_id", "bookings", ["user_id"])
    op.create_index("ix_bookings_status", "bookings", ["status"])
    op.create_index("ix_bookings_venue_time", "bookings", ["venue_id", "start_at", "end_at"])
    op.create_index("ix_bookings_user_status", "bookings", ["user_id", "status"])

    # 签到记录
    op.create_table(
        "booking_checkins",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False, comment="预约 ID"),
        sa.Column("qr_token", sa.String(length=128), nullable=True, comment="二维码标识"),
        sa.Column("check_in_at", sa.DateTime(), nullable=False, comment="签到时间"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="记录创建时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_booking_checkins_booking_id", "booking_checkins", ["booking_id"])

    # 信用分账户
    op.create_table(
        "credit_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="用户 ID"),
        sa.Column("score", sa.Integer(), nullable=False, comment="当前信用分（0-100）"),
        sa.Column("suspended_until", sa.DateTime(), nullable=True, comment="停权到期时间，NULL=未停权"),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
        sa.CheckConstraint("score >= 0 AND score <= 100", name="ck_credit_accounts_score_range"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_credit_accounts_user_id", "credit_accounts", ["user_id"])

    # 信用分流水
    op.create_table(
        "credit_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="用户 ID"),
        sa.Column("type", sa.String(length=32), nullable=False, comment="变动类型"),
        sa.Column("change", sa.Integer(), nullable=False, comment="变动分值（可正可负）"),
        sa.Column("balance_after", sa.Integer(), nullable=False, comment="变动后余额"),
        sa.Column("reason", sa.String(length=255), nullable=True, comment="原因"),
        sa.Column("related_booking_id", sa.Integer(), nullable=True, comment="关联预约 ID"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "type IN ('COMPLETE','CANCEL_LATE','NO_SHOW','APPEAL_REFUND')",
            name="ck_credit_records_type",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["related_booking_id"], ["bookings.id"], ondelete="SET NULL"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_credit_records_user_id", "credit_records", ["user_id"])
    op.create_index("ix_credit_records_type", "credit_records", ["type"])
    op.create_index("ix_credit_records_related_booking_id", "credit_records", ["related_booking_id"])

    # 爽约结算
    op.create_table(
        "no_show_settlements",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False, comment="预约 ID（唯一，保证幂等）"),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="用户 ID"),
        sa.Column("deducted_score", sa.Integer(), nullable=False, comment="扣分（爽约 -20）"),
        sa.Column("suspension_applied", sa.Boolean(), nullable=False, comment="是否触发停权"),
        sa.Column("settled_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="结算时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_no_show_settlements_booking_id", "no_show_settlements", ["booking_id"])
    op.create_index("ix_no_show_settlements_user_id", "no_show_settlements", ["user_id"])

    # 申诉
    op.create_table(
        "appeals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False, comment="关联爽约预约 ID"),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="申诉人 ID"),
        sa.Column("reason", sa.String(length=500), nullable=False, comment="申诉理由"),
        sa.Column("status", sa.String(length=16), nullable=False, comment="PENDING/APPROVED/REJECTED"),
        sa.Column("reviewed_by", sa.Integer(), nullable=True, comment="审核人 ID"),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True, comment="审核时间"),
        sa.Column("review_comment", sa.String(length=255), nullable=True, comment="审核意见"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="提交时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_appeals_booking_id", "appeals", ["booking_id"])
    op.create_index("ix_appeals_user_id", "appeals", ["user_id"])
    op.create_index("ix_appeals_status", "appeals", ["status"])

    # 申诉附件
    op.create_table(
        "appeal_attachments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("appeal_id", sa.Integer(), nullable=False, comment="申诉 ID"),
        sa.Column("file_name", sa.String(length=255), nullable=False, comment="文件名"),
        sa.Column("file_key", sa.String(length=500), nullable=True, comment="存储 key/路径"),
        sa.Column("file_type", sa.String(length=64), nullable=True, comment="MIME 类型"),
        sa.Column("file_size", sa.Integer(), nullable=True, comment="文件大小（字节）"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="上传时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["appeal_id"], ["appeals.id"], ondelete="CASCADE"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_appeal_attachments_appeal_id", "appeal_attachments", ["appeal_id"])

    # 操作审计日志
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("operator_id", sa.Integer(), nullable=True, comment="操作者 ID"),
        sa.Column("action", sa.String(length=64), nullable=False, comment="操作类型"),
        sa.Column("target_type", sa.String(length=64), nullable=True, comment="操作对象类型"),
        sa.Column("target_id", sa.Integer(), nullable=True, comment="操作对象 ID"),
        sa.Column("detail", sa.Text(), nullable=True, comment="操作详情（JSON 文本）"),
        sa.Column("ip_address", sa.String(length=64), nullable=True, comment="来源 IP"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False, comment="操作时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["operator_id"], ["users.id"], ondelete="SET NULL"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_audit_logs_operator_id", "audit_logs", ["operator_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("appeal_attachments")
    op.drop_table("appeals")
    op.drop_table("no_show_settlements")
    op.drop_table("credit_records")
    op.drop_table("credit_accounts")
    op.drop_table("booking_checkins")
    op.drop_table("bookings")
    op.drop_table("venue_maintenance")
    op.drop_table("venue_hours")
    op.drop_table("user_roles")
    op.drop_table("venues")
    op.drop_table("users")
    op.drop_table("colleges")
