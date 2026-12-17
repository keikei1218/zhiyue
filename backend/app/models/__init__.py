"""ORM 模型汇总导出。

Alembic 的 env.py 通过 `from app.models import Base` 获取元数据，
因此这里必须统一导出 Base（其定义位于 app.core.database）。
所有模型类在此集中导入，确保 metadata 完整注册。
"""
from app.core.database import Base

# 导入所有模型，使 SQLAlchemy 的 Base.metadata 完整注册全部表。
from app.models.college import College
from app.models.user import User
from app.models.user_role import UserRole
from app.models.venue import Venue, VenueHours, VenueMaintenance
from app.models.venue_special_rule import VenueSpecialRule
from app.models.booking import Booking, BookingCheckin
from app.models.credit import CreditAccount, CreditRecord
from app.models.no_show import NoShowSettlement
from app.models.appeal import Appeal, AppealAttachment
from app.models.audit_log import AuditLog
from app.models.venue_qr_credential import VenueQrCredential
from app.models.venue_numeric_code import VenueNumericCode

__all__ = [
    "Base",
    "College",
    "User",
    "UserRole",
    "Venue",
    "VenueHours",
    "VenueMaintenance",
    "VenueSpecialRule",
    "Booking",
    "BookingCheckin",
    "CreditAccount",
    "CreditRecord",
    "NoShowSettlement",
    "Appeal",
    "AppealAttachment",
    "AuditLog",
    "VenueQrCredential",
    "VenueNumericCode",
]
