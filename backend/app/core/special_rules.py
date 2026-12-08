"""特殊预约条件规则常量与枚举（阶段三 S3-5）。

供模型、Schema、业务层与前端复用，保证取值统一。
第一版仅支持四类规则，不做自由表达式规则引擎。
"""
from __future__ import annotations

# ---- 规则类型 ----
# 人数阈值：config = {"min_participants": int}
RULE_TYPE_PARTICIPANTS_THRESHOLD = "PARTICIPANTS_THRESHOLD"
# 活动类型：config = {"activity_types": [str, ...]}
RULE_TYPE_ACTIVITY_TYPE = "ACTIVITY_TYPE"
# 校外人员：config = {}
RULE_TYPE_EXTERNAL_PARTICIPANTS = "EXTERNAL_PARTICIPANTS"
# 特殊设备/布置：config = {"equipment_types": [str, ...]}
RULE_TYPE_SPECIAL_EQUIPMENT = "SPECIAL_EQUIPMENT"

RULE_TYPES: tuple[str, ...] = (
    RULE_TYPE_PARTICIPANTS_THRESHOLD,
    RULE_TYPE_ACTIVITY_TYPE,
    RULE_TYPE_EXTERNAL_PARTICIPANTS,
    RULE_TYPE_SPECIAL_EQUIPMENT,
)

# ---- 活动类型（第一版固定枚举）----
ACTIVITY_TYPES: tuple[str, ...] = (
    "ACADEMIC_LECTURE",       # 学术讲座
    "COMPETITION",            # 竞赛活动
    "COLLEGE_OFFICIAL_EVENT",  # 学院正式活动
    "CLUB_LARGE_EVENT",       # 社团大型活动
)

# ---- 特殊设备/布置（第一版固定枚举）----
EQUIPMENT_TYPES: tuple[str, ...] = (
    "PROFESSIONAL_AUDIO",          # 专业音响
    "MULTIPLE_WIRELESS_MICROPHONES",  # 多套无线麦克风
    "SPECIAL_SEATING_LAYOUT",       # 特殊桌椅布置
    "EXTRA_EQUIPMENT",             # 额外设备借用
)
