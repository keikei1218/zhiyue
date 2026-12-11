"""场地分类与发布状态常量（阶段七）。

供模型、Schema、业务层与前端复用，保证取值与中文展示统一。

设计约束：
- 分类是「受控枚举」，学生端展示时必须经中文映射，不得把英文 code 直接展示。
- 发布状态决定场地是否进入学生端公开列表；历史测试数据默认非 PUBLISHED。
- 数据来源标识用于区分正式场地 / 课程演示场地 / 历史测试数据。
"""
from __future__ import annotations

# ---- 场地分类（受控枚举）----
# 未知/无法判断的场地一律归入 OTHER。
CATEGORY_STUDY = "STUDY_ROOM"          # 自习空间
CATEGORY_GROUP = "GROUP_ROOM"          # 小组研讨室
CATEGORY_ACTIVITY = "ACTIVITY_ROOM"    # 活动空间
CATEGORY_CLASSROOM = "CLASSROOM"       # 普通教室
CATEGORY_OTHER = "OTHER"               # 其他/未分类

VENUE_CATEGORIES: tuple[str, ...] = (
    CATEGORY_STUDY,
    CATEGORY_GROUP,
    CATEGORY_ACTIVITY,
    CATEGORY_CLASSROOM,
    CATEGORY_OTHER,
)

# 分类 code -> 中文展示名（学生端统一映射，未知值安全兜底）。
CATEGORY_LABELS: dict[str, str] = {
    CATEGORY_STUDY: "自习空间",
    CATEGORY_GROUP: "小组研讨室",
    CATEGORY_ACTIVITY: "活动空间",
    CATEGORY_CLASSROOM: "普通教室",
    CATEGORY_OTHER: "其他场地",
}

# 分类搜索别名：口语化关键词 -> 分类 code。
# 用于场地列表关键词搜索时，把「自习室/研讨室/活动室」等常用表达映射到受控分类，
# 避免「自习室」与正式分类名「自习空间」不完全一致而搜不到对应分类下的场地。
# 匹配采用「别名 in 关键词」的子串包含，与 AI 找位服务 _CATEGORY_ALIASES 语义一致。
CATEGORY_SEARCH_ALIASES: tuple[tuple[str, str], ...] = (
    ("自习", CATEGORY_STUDY),       # 自习室/自习/上自习 -> 自习空间
    ("研讨", CATEGORY_GROUP),       # 研讨室 -> 小组研讨室
    ("讨论", CATEGORY_GROUP),       # 讨论室/讨论空间 -> 小组研讨室
    ("活动", CATEGORY_ACTIVITY),    # 活动室/活动大厅 -> 活动空间
    ("讲座", CATEGORY_ACTIVITY),    # 讲座 -> 活动空间
    ("教室", CATEGORY_CLASSROOM),   # 教室 -> 普通教室
)

# ---- 场地发布状态 ----
PUBLICATION_DRAFT = "DRAFT"        # 草稿：未发布，不进学生公开列表
PUBLICATION_PUBLISHED = "PUBLISHED"  # 已发布：学生端可见
PUBLICATION_DISABLED = "DISABLED"   # 已下架：不进入学生公开列表

PUBLICATION_STATUSES: tuple[str, ...] = (
    PUBLICATION_DRAFT,
    PUBLICATION_PUBLISHED,
    PUBLICATION_DISABLED,
)

PUBLICATION_LABELS: dict[str, str] = {
    PUBLICATION_DRAFT: "草稿",
    PUBLICATION_PUBLISHED: "已发布",
    PUBLICATION_DISABLED: "已下架",
}

# ---- 数据来源标识 ----
# 用于区分「正式场地 / 课程演示场地 / 历史测试数据」，仅内部使用，不展示给学生。
SOURCE_OFFICIAL = "OFFICIAL"    # 学校正式场地（授权人员录入）
SOURCE_DEMO = "DEMO"            # 课程演示场地（演示用途，非真实资源）
SOURCE_LEGACY = "LEGACY"        # 历史测试/压测遗留数据

VENUE_SOURCES: tuple[str, ...] = (
    SOURCE_OFFICIAL,
    SOURCE_DEMO,
    SOURCE_LEGACY,
)

SOURCE_LABELS: dict[str, str] = {
    SOURCE_OFFICIAL: "正式场地",
    SOURCE_DEMO: "演示场地",
    SOURCE_LEGACY: "历史测试数据",
}


# ---- 场地已配备设备（描述物理配置，区别于 special_rules 的「特殊审批设备」）----
EQUIPMENT_WHITEBOARD = "WHITEBOARD"      # 白板
EQUIPMENT_PROJECTOR = "PROJECTOR"        # 投影仪
EQUIPMENT_AIR_CONDITIONER = "AIR_CONDITIONER"  # 空调
EQUIPMENT_WIFI = "WIFI"                  # 无线网络
EQUIPMENT_POWER_OUTLET = "POWER_OUTLET"  # 电源插座
EQUIPMENT_COMPUTER = "COMPUTER"          # 电脑/终端

VENUE_EQUIPMENTS: tuple[str, ...] = (
    EQUIPMENT_WHITEBOARD,
    EQUIPMENT_PROJECTOR,
    EQUIPMENT_AIR_CONDITIONER,
    EQUIPMENT_WIFI,
    EQUIPMENT_POWER_OUTLET,
    EQUIPMENT_COMPUTER,
)

EQUIPMENT_LABELS: dict[str, str] = {
    EQUIPMENT_WHITEBOARD: "白板",
    EQUIPMENT_PROJECTOR: "投影仪",
    EQUIPMENT_AIR_CONDITIONER: "空调",
    EQUIPMENT_WIFI: "无线网络",
    EQUIPMENT_POWER_OUTLET: "电源插座",
    EQUIPMENT_COMPUTER: "电脑终端",
}


def equipment_label(code: str) -> str:
    """设备 code -> 中文；未知值安全兜底为原 code（不泄露技术细节时返回「其他设备」）。"""
    return EQUIPMENT_LABELS.get(code, "其他设备")


def category_label(code: str | None) -> str:
    """分类 code -> 中文；未知/缺失安全兜底为「其他场地」。"""
    if not code:
        return CATEGORY_LABELS[CATEGORY_OTHER]
    return CATEGORY_LABELS.get(code, CATEGORY_LABELS[CATEGORY_OTHER])


def publication_label(code: str | None) -> str:
    """发布状态 code -> 中文；未知兜底为「草稿」。"""
    if not code:
        return PUBLICATION_LABELS[PUBLICATION_DRAFT]
    return PUBLICATION_LABELS.get(code, PUBLICATION_LABELS[PUBLICATION_DRAFT])
