"""附加功能定义和注册表模块"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class AdditionalFeatureDefinition:
    """附加功能定义"""

    id: str
    name: str
    description: str
    trigger_keywords: list[str]  # 用于文本解析识别
    prompt_hint: str  # 给文物Agent的提示文本
    requires_params: list[str]  # 需要的参数列表


# 硬编码的功能注册表
ADDITIONAL_FEATURES: dict[str, AdditionalFeatureDefinition] = {
    "life_snapshot": AdditionalFeatureDefinition(
        id="life_snapshot",
        name="生成打卡照",
        description="为文物生成生活随拍风格的打卡照片",
        trigger_keywords=["打卡照", "生活随拍", "拍照", "生成打卡照"],
        prompt_hint="生成打卡照：为文物生成生活随拍风格的打卡照片",
        requires_params=[],
    ),
    # 预留位置，方便添加新功能
    # "feature_2": AdditionalFeatureDefinition(
    #     id="feature_2",
    #     name="功能2",
    #     description="功能2描述",
    #     trigger_keywords=["关键词1", "关键词2"],
    #     prompt_hint="功能2提示",
    #     requires_params=[],
    # ),
}


def get_features_prompt_text() -> str:
    """生成给文物Agent的功能列表文本"""
    if not ADDITIONAL_FEATURES:
        return ""

    lines = [
        "## 可用的附加功能",
        "你可以在对话中自然地提及以下附加功能，询问用户是否需要使用：",
    ]
    for feature in ADDITIONAL_FEATURES.values():
        lines.append(f"- {feature.name}：{feature.description}")

    lines.append("")
    lines.append('当你觉得合适时，可以说："要不要我用{功能名称}给你...？"')
    lines.append("系统会自动识别你的意图并询问用户。")
    lines.append("")
    lines.append("注意：不要过度推销功能，只在自然的对话场景中提及。")

    return "\n".join(lines)


def get_stage_manager_features_text() -> str:
    """生成给Stage Manager的功能列表文本"""
    if not ADDITIONAL_FEATURES:
        return "当前没有可用的附加功能。"

    lines = ["可用的附加功能："]
    for feature in ADDITIONAL_FEATURES.values():
        lines.append(f"- {feature.id}: {feature.name}")

    return "\n".join(lines)


def parse_feature_trigger(content: str) -> str | None:
    """
    从消息内容中解析附加功能触发

    Args:
        content: 消息内容

    Returns:
        功能ID，如果没有触发则返回None
    """
    for feature_id, feature_def in ADDITIONAL_FEATURES.items():
        for keyword in feature_def.trigger_keywords:
            if f"@{keyword}" in content:
                return feature_id
    return None
