"""Router Node - Intelligent routing to different experts"""
import datetime
import json
import logging
import os
import traceback
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from config import (
    DEFAULT_API_TIMEOUT,
    DEFAULT_ROUTER_MODEL,
    DEFAULT_ROUTER_TEMPERATURE,
)
from prompts import ROUTER_SYSTEM_PROMPT_ZH
from state import GraphState, RouterOutput
from utils.conv import build_xml_data
from utils.llm_monitoring import DetailedMonitoringCallback


def get_router_model() -> ChatOpenAI:
    """Get Router model instance with monitoring callback"""
    base_url = os.getenv("API_BASE")
    api_key = os.getenv("API_KEY")

    # 创建监控 callback
    monitoring_callback = DetailedMonitoringCallback()

    return ChatOpenAI(
        model=os.getenv("ROUTER_MODEL", DEFAULT_ROUTER_MODEL),
        api_key=SecretStr(api_key),
        base_url=base_url,
        temperature=float(os.getenv("ROUTER_TEMPERATURE", DEFAULT_ROUTER_TEMPERATURE)),
        request_timeout=float(os.getenv("API_TIMEOUT", DEFAULT_API_TIMEOUT)),
        callbacks=[monitoring_callback],
    )


async def router_node(state: GraphState) -> dict[str, Any]:
    """
    Router Node - Determines which expert to use

    If Program Guard forces a decision, skip model call.
    Otherwise, call Router model for routing.
    """
    # Check if Program Guard forces a decision
    force_expert = state.get("force_expert", "")
    if force_expert:
        # Force expert specified by Program Guard
        logging.info("Router decision forced by Program Guard", extra={
            "event": "router_forced",
            "expert": force_expert,
            "source": "program_guard",
            "state_summary": state.get("summary", ""),
            "history_length": len(state.get("history", []))
        })
        router_output = RouterOutput(
            expert=force_expert,
            notes=f"Expert '{force_expert}' forced by Program Guard",
        )
        return {
            "selected_expert": force_expert,
            "router_output": router_output,
        }
    if True:
        return {
            "selected_expert": 'process',
            "router_output": 'for process debug',
        }
    # Call Router model for intelligent routing
    model = get_router_model()

    msc_prompt = build_xml_data(state['history'])
    prompt = ROUTER_SYSTEM_PROMPT_ZH.format(
        msc_prompt=msc_prompt,
        star_name=state.get("star_name", "advisor"),
        date=datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        summary=state.get("summary", "{}"),
    )

    # 记录完整 prompt
    logging.info("Router LLM call prepared", extra={
        "event": "router_llm_prepared",
        "prompt": prompt,
        "model": os.getenv("ROUTER_MODEL", DEFAULT_ROUTER_MODEL),
        "history_length": len(state.get("history", []))
    })

    try:
        # 使用 with_structured_output 直接获取结构化输出
        structured_model = model.with_structured_output(RouterOutput, method="json_mode")
        router_output = await structured_model.ainvoke(prompt)

        # 记录结构化输出
        logging.info("Router structured response received", extra={
            "event": "router_structured_response",
            "expert": router_output.expert,
            "notes_length": len(router_output.notes)
        })

        # 记录解析后的结果
        logging.info("Router decision completed", extra={
            "event": "router_decision",
            "expert": router_output.expert,
            "notes": router_output.notes,
            "skill_pool": getattr(router_output, 'skill_pool', [])
        })

        expert = router_output.expert

        return {
            "selected_expert": expert,
            "router_output": router_output,
        }

    except Exception as e:
        logging.error("Router error occurred", extra={
            "event": "router_error",
            "error_type": type(e).__name__,
            "error_message": str(e),
            "traceback": traceback.format_exc(),
            "prompt": prompt
        })
        router_output = RouterOutput(
            expert="process",
            notes="Fallback due to router error",
        )
        return {
            "selected_expert": "process",
            "router_output": router_output,
        }
