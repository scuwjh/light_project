"""Zodiac Checker Node - Validate and fix zodiac sign mentions"""

import json
import logging
import os
import traceback
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, SecretStr

from config import DEFAULT_API_TIMEOUT
from state import GraphState
from utils.llm_monitoring import DetailedMonitoringCallback
from utils.zodiac_detect import contains_zodiac


class ZodiacVerificationResult(BaseModel):
    """星座验证结果的结构化输出"""

    mentioned: bool = Field(description="顾问是否提到了星座")
    correct: bool = Field(description="星座判断是否正确")
    correction: str | None = Field(
        description="如果提到了且说错了，输出修正后的完整句子；否则为null"
    )


# Zodiac validation prompt
ZODIAC_FIX_PROMPT = """# Role
你是一名专业的对话数据质检员。你的任务是核对顾问回复中的星座信息是否与用户提供的出生日期一致。

# Context
1. **Previous Conversation**: 包含了用户之前的对话，其中包含用户的出生日期。
2. **Advisor Reply**: 顾问即将发送的回复，其中可能包含对用户星座的判断。

# Steps
请按以下步骤执行：
1. **提取信息**: 在 `Previous Conversation` 中查找用户的出生日期。
2. **计算真值**: 根据出生日期计算出用户的真实星座。
3. **分析回复**: 检查 `Advisor Reply` 中是否提到了具体的星座名称。
4. **判断正误**:
   - 如果提到了星座，将其与真实星座对比，判断是否正确。
   - 如果未提到星座，判断为未提及。
   - *注意*，有些人名和星座的名字是一样的，请注意判别哪些是星座，哪些是人名
5. **生成修正**:
   - 如果顾问提到了星座但说错了，请将原句中的错误星座替换为正确的星座，保持句子其他部分不变；如果没提或提对了，则不需要修正。
   - 如果顾问对于人物信息的对应出现了错误，也需要进行修正（比如：本来是用户本人的星座，但是被判定为其他人物的星座）。

# Input Data
Previous Conversation:
{conversation_history}

Advisor Reply:
{reply_text}

# Output Format
请务必严格按照以下 JSON 格式输出，不要包含任何其他文字：

{{
  "mentioned": boolean,  // 顾问是否提到了星座 (true/false)
  "correct": boolean,    // 星座判断是否正确 (如果未提到，请填 false)
  "correction": string   // 如果提到了且说错了，输出修正后的完整句子；如果没提或提对了，输出 null
}}

# Note
- 星座日期范围参考：
  Aries (Mar 21 - Apr 19), Taurus (Apr 20 - May 20), Gemini (May 21 - Jun 20),
  Cancer (Jun 21 - Jul 22), Leo (Jul 23 - Aug 22), Virgo (Aug 23 - Sep 22),
  Libra (Sep 23 - Oct 22), Scorpio (Oct 23 - Nov 21), Sagittarius (Nov 22 - Dec 21),
  Capricorn (Dec 22 - Jan 19), Aquarius (Jan 20 - Feb 18), Pisces (Feb 19 - Mar 20).
- 如果用户未提供出生日期，导致无法计算，则 "mentioned" 基于顾问是否说了算，"correct" 默认为 false，"correction" 输出 null。
"""


def format_conversation_history(history: list[dict]) -> str:
    """
    格式化对话历史为可读文本

    Args:
        history: 对话历史列表

    Returns:
        格式化后的对话文本
    """
    lines = []
    for i, msg in enumerate(history, 1):
        role = "User" if msg.get("from_user") else "Advisor"
        text = msg.get("text", "")
        lines.append(f"[{i}] {role}: {text}")
    return "\n".join(lines)


async def verify_zodiac_with_llm(
    history: list[dict],
    reply_text: str,
    model: str = "gpt-4o-mini",
    temperature: float = 0.0,
) -> ZodiacVerificationResult:
    """
    使用LLM验证星座信息是否正确

    Args:
        history: 对话历史
        reply_text: 待验证的回复文本
        model: 使用的模型名称
        temperature: 温度参数

    Returns:
        ZodiacVerificationResult: 验证结果对象
    """
    conversation_history = format_conversation_history(history)
    prompt = ZODIAC_FIX_PROMPT.format(
        conversation_history=conversation_history,
        reply_text=reply_text,
    )

    base_url = os.getenv("API_BASE")
    api_key = os.getenv("API_KEY")

    # 创建监控 callback
    monitoring_callback = DetailedMonitoringCallback()

    llm = ChatOpenAI(
        model=model,
        temperature=temperature,
        api_key=SecretStr(api_key),
        base_url=base_url,
        request_timeout=float(os.getenv("API_TIMEOUT", DEFAULT_API_TIMEOUT)),
        callbacks=[monitoring_callback],
    )

    # 记录完整 prompt
    logging.info("Zodiac verification LLM call prepared", extra={
        "event": "zodiac_llm_prepared",
        "prompt": prompt,
        "reply_text": reply_text,
        "model": model
    })

    try:
        # 使用 with_structured_output 直接获取结构化输出
        structured_llm = llm.with_structured_output(ZodiacVerificationResult, method="json_mode")
        result = await structured_llm.ainvoke(prompt)

        # 记录结构化结果
        logging.info("Zodiac verification result received", extra={
            "event": "zodiac_verification_result",
            "mentioned": result.mentioned,
            "correct": result.correct,
            "correction": result.correction
        })

        return result

    except Exception as e:
        logging.error("Zodiac verification failed", extra={
            "event": "zodiac_verification_error",
            "error_type": type(e).__name__,
            "error_message": str(e),
            "traceback": traceback.format_exc(),
            "prompt": prompt,
            "reply_text": reply_text
        })
        # 返回安全的默认值
        return ZodiacVerificationResult(
            mentioned=False, correct=False, correction=None
        )


async def zodiac_checker_node(state: GraphState) -> dict[str, Any]:
    """
    Zodiac Checker Node - 验证并修正星座信息

    检查流程:
    1. 检测回复中是否包含星座名称
    2. 如果包含, 调用LLM验证星座是否正确
    3. 如果错误，使用修正后的文本替换

    Args:
        state: 图状态

    Returns:
        更新后的状态字典
    """
    draft_response = state.get("draft_response", "")
    history = state.get("history", [])

    # 快速检测：如果不包含星座，直接通过
    if not contains_zodiac(draft_response):
        logging.info("Zodiac check passed - no signs detected", extra={
            "event": "zodiac_check",
            "detected": False,
            "response": draft_response,
            "response_length": len(draft_response)
        })
        return {
            "draft_response": draft_response,
        }

    logging.info("Zodiac detected in response", extra={
        "event": "zodiac_detected",
        "response": draft_response,
        "response_length": len(draft_response)
    })

    # 调用LLM验证星座
    verification_result = await verify_zodiac_with_llm(history, draft_response)

    if verification_result.mentioned and not verification_result.correct and verification_result.correction:
        logging.warning("Zodiac correction applied", extra={
            "event": "zodiac_correction",
            "original": draft_response,
            "corrected": verification_result.correction,
            "original_length": len(draft_response),
            "corrected_length": len(verification_result.correction)
        })
        return {
            "draft_response": verification_result.correction,
        }

    logging.info("Zodiac information verified as correct", extra={
        "event": "zodiac_verified",
        "response": draft_response,
        "mentioned": verification_result.mentioned,
        "correct": verification_result.correct
    })
    return {
        "draft_response": draft_response,
    }
