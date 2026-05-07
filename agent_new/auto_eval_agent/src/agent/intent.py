"""
Intent resolution and validation.

Provides intent parsing from user queries using LLM.
"""

from __future__ import annotations

from typing import cast

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, field_validator

from .config import (
    EvaluationMode,
    PROMPT_REGISTRY,
)


class IntentParams(BaseModel):
    """Intent parsing result model."""
    evaluation_mode: str  # "single_sub_item" | "single_conversation"
    file_name: str
    prompt_keys: list[str]
    conversation_id: str | None = None
    evaluation_count: int = 3
    confidence: float = 1.0  # 解析置信度 0-1
    inferred_fields: list[str] = []  # 推断的字段列表

    @field_validator('conversation_id', mode='before')
    @classmethod
    def convert_conversation_id_to_string(cls, v):
        if v is None:
            return v
        return str(v)


def resolve_intent(
    query: str,
    files: list[str],
    prompt_keys: list[str],
    model: ChatOpenAI,
) -> IntentParams:
    """
    Resolve user intent from query using LLM.

    Args:
        query: User query
        files: Available files
        prompt_keys: Available prompt keys
        model: LLM model

    Returns:
        IntentParams with resolved parameters
    """
    file_list = "\n".join(f"- {name}" for name in files)
    prompt_list = "\n".join(f"- {key}" for key in prompt_keys)

    system_prompt = f"""你是评估任务参数解析助手。请从用户的评估需求中提取以下参数：

## 参数说明

1. **evaluation_mode**: 评估模式
   - "single_sub_item": 单个子项评估（评估整个文件中的所有对话）
     * 可以使用一个或多个评估标准
     * 关键词：子项评估、多个子项、批量评估、评估文件
   - "single_conversation": 单个订单评估（评估文件中的单个对话）
     * 可以使用多个评估标准
     * 必须指定 conversation_id
     * 关键词：单个订单、单个对话、conversation
   - 判断依据：是否提到了具体的 conversation_id 或订单编号

2. **file_name**: 要评估的文件名
   - 从可选文件列表中选择
   - 可选文件：
{file_list}

3. **prompt_keys**: 评估标准列表
   - 可选标准：
{prompt_list}
   - 可以选择一个或多个标准
   - 关键词："所有规则"表示全部标准

4. **conversation_id**: 对话ID（仅单个订单模式需要）
   - 格式：conversation_001, 001, 1 等
   - 提取数字部分，但必须以字符串格式返回（例如："5" 而不是 5）
   - 如果用户没有提到具体的对话ID，则为 null

5. **evaluation_count**: 评估次数（默认5）
   - 关键词：评估X次、运行X次

6. **confidence**: 你对解析结果的置信度（0-1）
   - 如果用户输入完整明确，设置为1.0
   - 如果有推断或不确定，降低置信度

7. **inferred_fields**: 推断的字段列表
    - 列出所有使用默认值或推断得出的字段名

## 输出格式
只输出 JSON，不要包含任何其他内容。"""

    messages = [
        ("system", system_prompt),
        ("user", f"解析需求：{query}")
    ]

    structured_llm = model.with_structured_output(IntentParams, method="json_mode")
    try:
        response = cast(IntentParams, structured_llm.invoke(messages))
        return response
    except Exception as e:
        # Fallback to defaults on error
        print(f"意图解析失败: {e}，使用默认值")
        return IntentParams(
            evaluation_mode="single_sub_item",
            file_name=files[0] if files else "",
            prompt_keys=[prompt_keys[0]] if prompt_keys else [],
            conversation_id=None,
            evaluation_count=3,
            confidence=0.3,
            inferred_fields=["evaluation_mode", "prompt_keys", "evaluation_count"]
        )


def validate_intent_params(
    intent_params: IntentParams,
    file_map: dict[str, str],
    available_prompt_keys: list[str],
) -> tuple[list[str], list[str]]:
    """
    Validate intent parameters.

    Args:
        intent_params: Intent parameters to validate
        file_map: Available files map
        available_prompt_keys: Available prompt keys

    Returns:
        Tuple of (warnings, errors)
    """
    warnings = []
    errors = []

    # Validate: single_sub_item mode can now have multiple prompt_keys (concurrent evaluation)
    if intent_params.evaluation_mode == "single_sub_item":
        if len(intent_params.prompt_keys) == 0:
            errors.append("❌ 单个子项模式至少需要 1 个评估规则")
        # Removed restriction: now allows multiple rules for concurrent evaluation

    # Validate: single_conversation mode needs conversation_id
    if intent_params.evaluation_mode == "single_conversation":
        if not intent_params.conversation_id:
            errors.append("❌ 单个订单模式需要指定 conversation_id")

    # Validate: file existence
    if intent_params.file_name not in file_map:
        errors.append(f"❌ 文件不存在: {intent_params.file_name}")

    # Validate: prompt keys
    invalid_keys = [k for k in intent_params.prompt_keys if k not in available_prompt_keys]
    if invalid_keys:
        errors.append(f"❌ 无效的评估规则: {', '.join(invalid_keys)}")

    # Warnings: high evaluation count
    if intent_params.evaluation_count > 10:
        warnings.append(f"⚠️ 评估次数较高 ({intent_params.evaluation_count})，可能需要较长时间")

    # Warnings: inferred fields with low confidence
    if intent_params.inferred_fields and intent_params.confidence < 0.7:
        inferred_str = ", ".join(intent_params.inferred_fields)
        warnings.append(f"⚠️ 以下参数是推断得出的，请确认是否正确：{inferred_str}")

    return warnings, errors
