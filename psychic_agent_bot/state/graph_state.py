"""State definitions for LangGraph MVP"""


from collections.abc import Sequence
from typing import Annotated

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from config import ExpertType


class RouterOutput(BaseModel):
    """Structured output from Router model"""

    expert: ExpertType = Field(
        description="Selected expert: process, interpret, payment, exploratory"
    )

    notes: str = Field(
        default="",
        description="Actionable guidance for Generator, no more than 10 words.",
    )


class GraphState(TypedDict, total=False):
    """Main state for the LangGraph workflow"""

    # Session data
    order_id: str
    star_name: str
    order_duration_ts_ms: int # 订单持续时间 毫秒
    summary: str
    messages: Annotated[Sequence[BaseMessage], add_messages]
    product: str # healux/genescope/zendiac

    # Raw conversation for analysis
    history: list[dict]  # [{"from_user": bool, "text": str, "is_easy": bool}]

    # state
    last_rush_ts_ms: int # 上次一次催单的时间

    # Program Guard outputs
    force_expert: ExpertType # 强制专家
    recommand_experts: list[ExpertType] # 推荐专家

    # Router outputs
    router_output: RouterOutput | None

    # User Intent
    user_intent: str
    user_intent_reason: str
    update_intent_user_msg_cnt: int # 更新user_intent时用户的消息长度

    # Expert/Skill selection
    selected_expert: ExpertType
    selected_skills: list[str]
    loaded_skill_content: str

    # Generation outputs
    draft_response: str
    final_response: str

    # Checker outputs
    check_passed: bool
    check_errors: list[str]
