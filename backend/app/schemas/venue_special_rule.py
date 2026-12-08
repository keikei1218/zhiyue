"""场地特殊预约条件 Schema（阶段三 S3-5）。

四类规则类型的 config 结构固定，采用 model_validator 做结构校验：
- 人数阈值：{"min_participants": int>0}
- 活动类型：{"activity_types": [activity_code, ...]}（去重后非空）
- 校外人员：{}
- 特殊设备：{"equipment_types": [equipment_code, ...]}（去重后非空）
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.special_rules import (
    ACTIVITY_TYPES,
    EQUIPMENT_TYPES,
    RULE_TYPE_ACTIVITY_TYPE,
    RULE_TYPE_EXTERNAL_PARTICIPANTS,
    RULE_TYPE_PARTICIPANTS_THRESHOLD,
    RULE_TYPE_SPECIAL_EQUIPMENT,
    RULE_TYPES,
)


class SpecialRuleItem(BaseModel):
    """单条特殊预约规则（请求/响应通用）。"""

    rule_type: str = Field(..., description="规则类型")
    is_enabled: bool = Field(..., description="是否启用")
    config: dict = Field(default_factory=dict, description="结构化配置")

    @model_validator(mode="after")
    def _validate_rule(self) -> "SpecialRuleItem":
        rt = self.rule_type
        if rt not in RULE_TYPES:
            raise ValueError(f"rule_type 仅支持 {RULE_TYPES}")

        if rt == RULE_TYPE_PARTICIPANTS_THRESHOLD:
            mp = self.config.get("min_participants")
            if not isinstance(mp, int) or isinstance(mp, bool) or mp <= 0:
                raise ValueError("人数规则 config.min_participants 必须为大于 0 的整数")
            # 只允许这一个键，避免额外字段
            if set(self.config.keys()) != {"min_participants"}:
                raise ValueError("人数规则 config 仅允许 min_participants 字段")

        elif rt == RULE_TYPE_ACTIVITY_TYPE:
            types = self.config.get("activity_types")
            if not isinstance(types, list) or not types:
                raise ValueError("活动类型规则 config.activity_types 必须为非空数组")
            if any(t not in ACTIVITY_TYPES for t in types):
                raise ValueError(f"activity_types 仅支持 {ACTIVITY_TYPES}")
            if len(set(types)) != len(types):
                raise ValueError("activity_types 不允许重复选项")
            if set(self.config.keys()) != {"activity_types"}:
                raise ValueError("活动类型规则 config 仅允许 activity_types 字段")

        elif rt == RULE_TYPE_EXTERNAL_PARTICIPANTS:
            if self.config != {}:
                raise ValueError("校外人员规则 config 必须为空对象 {}")

        elif rt == RULE_TYPE_SPECIAL_EQUIPMENT:
            types = self.config.get("equipment_types")
            if not isinstance(types, list) or not types:
                raise ValueError("设备规则 config.equipment_types 必须为非空数组")
            if any(t not in EQUIPMENT_TYPES for t in types):
                raise ValueError(f"equipment_types 仅支持 {EQUIPMENT_TYPES}")
            if len(set(types)) != len(types):
                raise ValueError("equipment_types 不允许重复选项")
            if set(self.config.keys()) != {"equipment_types"}:
                raise ValueError("设备规则 config 仅允许 equipment_types 字段")

        return self


class SpecialRulesReplaceRequest(BaseModel):
    """整体替换场地特殊规则（PUT 请求体）。"""

    rules: list[SpecialRuleItem] = Field(default_factory=list, description="规则列表（空数组=清空）")

    @model_validator(mode="after")
    def _validate_no_duplicate_type(self) -> "SpecialRulesReplaceRequest":
        seen: list[str] = []
        for r in self.rules:
            if r.rule_type in seen:
                raise ValueError(f"rule_type {r.rule_type} 重复，同一类型最多出现一次")
            seen.append(r.rule_type)
        return self


class SpecialRulesResponse(BaseModel):
    """场地特殊规则查询响应。"""

    venue_id: int
    rules: list[SpecialRuleItem] = Field(default_factory=list)
