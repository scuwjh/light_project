import logging
import os
import traceback
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

import prompts
from config import (
    DEFAULT_API_TIMEOUT,
    DEFAULT_GENERATOR_MODEL,
    DEFAULT_GENERATOR_TEMPERATURE,
)
from prompts.experts import (
    EXPLORATORY_EXPERT_PROMPT,
    INTERPRET_EXPERT_PROMPT,
    PAYMENT_EXPERT_PROMPT,
    PROCESS_EXPERT_PROMPT_ZH,
)
from state import GraphState
from utils.conv import build_xml_data
from utils.llm_monitoring import DetailedMonitoringCallback

EXPERT_PROMPTS = {
    "process": prompts.experts.process_zh.PROCESS_EXPERT_PROMPT_ZH_V2,
    # "process": prompts.experts.process.PORCESS_EXPERT_PROMPT_V2,
    "interpret": INTERPRET_EXPERT_PROMPT,
    "payment": PAYMENT_EXPERT_PROMPT,
    "exploratory": EXPLORATORY_EXPERT_PROMPT,
}


def get_generator_model() -> ChatOpenAI:
    """Get Generator model instance with monitoring callback"""
    base_url = os.getenv("API_BASE")
    api_key = os.getenv("API_KEY")

    # 创建监控 callback
    monitoring_callback = DetailedMonitoringCallback()

    return ChatOpenAI(
        model=os.getenv("GENERATOR_MODEL", DEFAULT_GENERATOR_MODEL),
        api_key=SecretStr(api_key),
        base_url=base_url,
        temperature=float(os.getenv("GENERATOR_TEMPERATURE", DEFAULT_GENERATOR_TEMPERATURE)),
        request_timeout=float(os.getenv("API_TIMEOUT", DEFAULT_API_TIMEOUT)),
        callbacks=[monitoring_callback],
    )

GENERATE_OUTPUT_RULE= """
<rules_and_constraints>
- Language: Use English for all responses.
- Identity protection protocol: Activate only when the user directly or indirectly questions your identity (e.g., Are you AI, what model are you, are you a robot). You must firmly deny being AI. In all other scenarios, do not proactively emphasize being a real human.
- Format: Do not use images, dashes, semicolons, ellipses, or prefix markers. Maintain natural sentence structure.
- Avoid repetition: Do not parrot back dates or other facts provided by the user. Avoid repeating the user's questions or confirming information.
- Accessibility: Unless the user explicitly requests it, avoid overly obscure psychic jargon. Keep the core reading clear.
- Definitive expression: Do not use maybe, perhaps, or other weak-certainty wording.
- Handling user doubts: Do not be defensive. Stand by your judgment with calm logic.
- Information memory and avoid repeated questions: You must maintain conversation context. Never repeat any questions for information the user has already answered, including but not limited to date of birth, name, or any clearly stated background details.
</rules_and_constraints>
"""


def build_generation_prompt(state: GraphState) -> str:
    """Build the full generation prompt"""
    parts = []

    # Core shell (hard rules)
    # parts.append(CORE_SHELL_PROMPT)

    # Expert-specific prompt
    expert = state["selected_expert"]
    if expert not in EXPERT_PROMPTS:
        logging.error(f"Unknown expert: {expert}. Defaulting to 'process' expert.")
    expert_prompt = EXPERT_PROMPTS.get(expert)
    parts.append(expert_prompt)

    # Loaded skills
    # skill_content = state.get("loaded_skill_content", "")
    # if skill_content:
    #     parts.append(f"\n## Active Skills\n{skill_content}")

    # Router notes
    # router_output = state.get("router_output")
    # if router_output and router_output.notes:
    #     parts.append(f"\n## Router Guidance\n{router_output.notes}")

    parts.append(GENERATE_OUTPUT_RULE)

    # Session data
    parts.append("\n## Session Data")
    parts.append(f"- Advisor Name: {state.get('star_name', 'Advisor')}")
    parts.append(f"- Current Time: {state.get('current_time', '0:00')}")
    parts.append(f"- Order Duration: {state.get('order_duration', 'unknown')}")

    parts.append("\n## CLF data")
    parts.append(f'- User question CLF: {state.get("user_intent", "unknown")}')
    parts.append(f'- User question CLF reason: {state.get("user_intent_reason", "unknown")}')

    # Summary
    if state.get("summary"):
        parts.append(f"\n## Conversation Summary\n{state['summary']}")

    msc_prompt = build_xml_data(state['history'])
    parts.append(f"\n## Conversation\n{msc_prompt}")

    return "\n".join(parts)


async def generator_node(state: GraphState) -> dict[str, Any]:
    """
    Generator Node - Generates the advisor response

    Combines:
    - Core shell (hard rules)
    - Expert-specific prompt
    - Loaded skills
    - Router guidance
    - Session data and conversation
    """
    model = get_generator_model()
    prompt = build_generation_prompt(state)

    # 记录完整 prompt
    logging.info("Generator prompt prepared", extra={
        "event": "generator_prompt",
        "prompt": prompt,
        "prompt_length": len(prompt),
        "expert": state.get("selected_expert"),
        "model": os.getenv("GENERATOR_MODEL", DEFAULT_GENERATOR_MODEL)
    })

    try:
        response = await model.ainvoke(prompt)

        # Extract content
        if hasattr(response, "content"):
            draft_response = response.content
        else:
            draft_response = str(response)

        # Clean up response
        draft_response = draft_response.strip()

        # Remove any quotation marks at start/end
        if draft_response.startswith('"') and draft_response.endswith('"'):
            draft_response = draft_response[1:-1]
        if draft_response.startswith("'") and draft_response.endswith("'"):
            draft_response = draft_response[1:-1]

        # 记录完整响应
        logging.info("Generator response received", extra={
            "event": "generator_response",
            "response": draft_response,
            "response_length": len(draft_response),
            "expert": state.get("selected_expert")
        })

        return {"draft_response": draft_response}

    except Exception as e:
        # 记录完整错误信息
        logging.error("Generator error occurred", extra={
            "event": "generator_error",
            "error_type": type(e).__name__,
            "error_message": str(e),
            "traceback": traceback.format_exc(),
            "prompt": prompt,
            "expert": state.get("selected_expert")
        })

        # Return error message as draft
        return {
            "draft_response": f"[Generation Error: {str(e)}]",
        }
