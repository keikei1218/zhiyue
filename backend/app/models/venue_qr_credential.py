"""场地二维码签到凭证模型（S5-1 / S5-1-A 加固）。

设计约束（依据《阶段五详细实施计划》§4）：
- 凭证代表「本系统内某场地的有效签到凭证」，不代表门禁授权；
- 必须绑定具体 venue，不可预测，支持过期与撤销；
- 二维码 / 凭证内不得包含 AppSecret、JWT Secret、数据库密码、用户 Token；
- 分为两种模式：
  - ``production``  正式场地二维码（服务端签发/管理）；
  - ``development`` 开发测试码（仅 development/test 环境启用，页面明确标注「测试码」）。

S5-1-A 加固（服务端 fail-closed 门控）：
1. ``mode`` 不再有任何隐式默认值（0005 曾带 ``server_default='production'``，
   导致「不写 mode 的 INSERT」被静默当成正式凭证）。0006 迁移会移除该默认值。
2. 新增 ``issuance`` 签发来源列：
   - ``seed_tool`` 由本项目签发工具显式写入，是服务端唯一信任的来源；
   - ``legacy``   0006 之前已存在的历史凭证（来源不可核验），服务端一律拒绝。
   历史凭证不会被自动升级为正式凭证；必须由签发工具重新生成。
3. 服务端在 ``app/services/qr_credential.py`` 对
   ``app_env × mode × issuance × is_active × expires_at × venue_id`` 做联合校验，
   未知环境 / 缺少 mode / 非法 mode / 来源不明一律 fail-closed。

token 采用 ``secrets.token_urlsafe(32)`` 生成，不可预测、非连续 ID。
本阶段存储原始 token 以便开发测试码直接比对与演示；
如需更高安全强度（只存摘要），可在阶段七管理后台配置页面评估迁移，
不得在本阶段擅自引入第二套积分/凭证体系。
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# 凭证模式枚举（服务端信任的白名单，严格相等，不做归一化/大小写折叠）。
CREDENTIAL_MODE_PRODUCTION = "production"
CREDENTIAL_MODE_DEVELOPMENT = "development"

CREDENTIAL_MODES: tuple[str, ...] = (
    CREDENTIAL_MODE_PRODUCTION,
    CREDENTIAL_MODE_DEVELOPMENT,
)

# 签发来源枚举。
# seed_tool：本项目签发工具显式创建（唯一被服务端信任的来源）。
# legacy：0006 迁移前的历史凭证，来源不可核验，fail-closed 一律拒绝。
CREDENTIAL_ISSUANCE_SEED_TOOL = "seed_tool"
CREDENTIAL_ISSUANCE_LEGACY = "legacy"
CREDENTIAL_TRUSTED_ISSUANCES: tuple[str, ...] = (CREDENTIAL_ISSUANCE_SEED_TOOL,)


class VenueQrCredential(Base):
    """场地二维码签到凭证。"""

    __tablename__ = "venue_qr_credentials"
    __table_args__ = (
        # 凭证查询常用：按场地 + 是否有效 + 过期时间。
        Index("ix_venue_qr_venue_active", "venue_id", "is_active"),
        # S5-1-A：按场地 + 模式 + 有效状态检索。
        Index("ix_venue_qr_venue_mode_active", "venue_id", "mode", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True, comment="绑定场地 ID"
    )
    # 不可预测的凭证令牌（secrets.token_urlsafe）。
    token: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True, index=True, comment="凭证令牌（不可预测）"
    )
    # 模式：production 正式场地码 / development 开发测试码。
    # 注意：无客户端/服务端默认值。任何未显式给出 mode 的写入都应在数据库层失败，
    # 绝不能被静默当成正式凭证（0006 已移除 server_default）。
    mode: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="凭证模式（必须显式写入，无默认值）"
    )
    # 签发来源；ORM 侧默认 legacy 是 fail-closed 的兜底，签发工具必须显式写 seed_tool。
    issuance: Mapped[str] = mapped_column(
        String(24), nullable=False, default=CREDENTIAL_ISSUANCE_LEGACY,
        comment="签发来源：seed_tool=本项目签发工具 / legacy=历史来源不明（一律拒绝）",
    )
    # 是否有效（撤销即置 False）。
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="是否有效（撤销即 False）"
    )
    # 过期时间；NULL 表示不过期（仍可被 is_active 撤销）。
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="过期时间，NULL=不过期"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), comment="创建时间"
    )

    venue: Mapped["Venue"] = relationship()

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<VenueQrCredential id={self.id} venue_id={self.venue_id} "
            f"mode={self.mode} issuance={self.issuance} active={self.is_active}>"
        )
