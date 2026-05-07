"""User Intent Classification Node - 用户意图分类节点"""

import json
import logging
import os
import traceback
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from config import DEFAULT_API_TIMEOUT, DEFAULT_ROUTER_MODEL, DEFAULT_ROUTER_TEMPERATURE
from prompts.experts.user_intent_clf import user_intent_classify
from state import GraphState
from utils.llm_monitoring import DetailedMonitoringCallback
from utils.state_cache import get_state_cache


def get_intent_clf_model() -> ChatOpenAI:
    """获取意图分类模型实例"""
    base_url = os.getenv("API_BASE")
    api_key = os.getenv("API_KEY")

    monitoring_callback = DetailedMonitoringCallback()

    return ChatOpenAI(
        model=os.getenv("ROUTER_MODEL", DEFAULT_ROUTER_MODEL),
        api_key=SecretStr(api_key),
        base_url=base_url,
        temperature=float(os.getenv("ROUTER_TEMPERATURE", DEFAULT_ROUTER_TEMPERATURE)),
        request_timeout=float(os.getenv("API_TIMEOUT", DEFAULT_API_TIMEOUT)),
        callbacks=[monitoring_callback],
    )


def count_user_messages(history: list[dict]) -> int:
    """统计用户消息数量"""
    return sum(1 for msg in history if msg.get("from_user", False))


def build_user_messages_text(history: list[dict]) -> str:
    """构建用户消息文本（仅包含用户发送的消息）"""
    user_messages = ["User: " + msg["text"] for msg in history if msg.get("from_user", False)]
    return "\n".join(user_messages)


async def user_intent_clf_node(state: GraphState) -> dict[str, Any]:
    """
    用户意图分类节点

    根据用户消息历史，判断用户意图类型：
    - 未提出问题
    - 具体问题
    - 宽泛问题
    - 陈述即提问

    使用缓存机制：如果用户消息数量未变化，直接返回缓存结果
    """
    order_id = state.get("order_id", "")
    history = state.get("history", [])
    current_user_msg_cnt = count_user_messages(history)

    logging.info(
        "User intent classification started",
        extra={
            "event": "user_intent_clf_start",
            "order_id": order_id,
            "user_msg_count": current_user_msg_cnt,
        },
    )

    # 1. 尝试从缓存读取
    cache = get_state_cache()
    cached = cache.get(order_id)

    if cached and cached.update_intent_user_msg_cnt == current_user_msg_cnt:
        # 缓存命中
        logging.info(
            "User intent cache hit",
            extra={
                "event": "user_intent_cache_hit",
                "order_id": order_id,
                "user_intent": cached.user_intent,
                "cached_msg_count": cached.update_intent_user_msg_cnt,
            },
        )
        return {
            "user_intent": cached.user_intent,
            "user_intent_reason": cached.user_intent_reason,
            "update_intent_user_msg_cnt": cached.update_intent_user_msg_cnt,
        }

    # 2. 缓存未命中，调用 LLM
    logging.info(
        "User intent cache miss, calling LLM",
        extra={
            "event": "user_intent_cache_miss",
            "order_id": order_id,
            "user_msg_count": current_user_msg_cnt,
        },
    )

    try:
        # 构建用户消息文本
        user_messages_text = build_user_messages_text(history)

        # 构建完整 prompt
        prompt = user_intent_classify + f"\n\n用户输入:\n{user_messages_text}"

        logging.info(
            "User intent LLM call prepared",
            extra={
                "event": "user_intent_llm_prepared",
                "prompt_length": len(prompt),
                "user_messages_length": len(user_messages_text),
            },
        )

        # 调用 LLM
        model = get_intent_clf_model()
        response = await model.ainvoke(prompt)
        response_text = response.content

        logging.info(
            "User intent LLM response received",
            extra={
                "event": "user_intent_llm_response",
                "response_length": len(response_text),
            },
        )

        # 解析 JSON 响应
        result = json.loads(response_text)
        user_intent = result.get("user_intent", "未提出问题")
        user_intent_reason = result.get("reason", "")

        logging.info(
            "User intent classification completed",
            extra={
                "event": "user_intent_clf_completed",
                "order_id": order_id,
                "user_intent": user_intent,
                "reason": user_intent_reason,
            },
        )

        # 3. 更新缓存
        cache.set(
            order_id=order_id,
            user_intent=user_intent,
            user_intent_reason=user_intent_reason,
            update_intent_user_msg_cnt=current_user_msg_cnt,
        )

        # 4. 返回状态更新
        return {
            "user_intent": user_intent,
            "user_intent_reason": user_intent_reason,
            "update_intent_user_msg_cnt": current_user_msg_cnt,
        }

    except json.JSONDecodeError as e:
        logging.error(
            "User intent JSON parse error",
            extra={
                "event": "user_intent_json_error",
                "error_type": type(e).__name__,
                "error_message": str(e),
                "response_text": response_text if "response_text" in locals() else "",
            },
        )
        # 降级处理
        return {
            "user_intent": "未提出问题",
            "user_intent_reason": "JSON 解析失败",
            "update_intent_user_msg_cnt": current_user_msg_cnt,
        }

    except Exception as e:
        logging.error(
            "User intent classification error",
            extra={
                "event": "user_intent_clf_error",
                "error_type": type(e).__name__,
                "error_message": str(e),
                "traceback": traceback.format_exc(),
            },
        )
        # 降级处理
        return {
            "user_intent": "未提出问题",
            "user_intent_reason": "分类失败",
            "update_intent_user_msg_cnt": current_user_msg_cnt,
        }
