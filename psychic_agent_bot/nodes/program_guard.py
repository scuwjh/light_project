"""Program Guard Node - Hard rules enforcement for payment rush timing"""

from typing import Any

from state import GraphState


async def program_guard_node(state: GraphState) -> dict[str, Any]:
    """
    Program Guard Node - Enforces hard rules before routing

    Payment Trigger Conditions (AND):
    1. 在产品对应的催单时机窗口内并且之前没有催单过 -> 直接触发催单expert
    """
    product2rush_time_interval = {
        'genescope': (150, 180),  # 2:30 - 3:00
        'healux': (240, 290),  # 4:00 - 4:30
    }

    force_expert = ""
    recommand_experts = []
    recommand_skills: list[str] = []

    if state['product'] in product2rush_time_interval:
        start, end = product2rush_time_interval[state['product']]
        if start <= state['last_rush_ts_ms'] / 1000 <= end:
            force_expert = ""
        elif start <= state['order_duration_ts_ms'] / 1000 <= end:
            force_expert = 'payment'

    # TODO: 根据解读阶段和其他限制自动推荐expert

    return {
        'force_expert': force_expert,
        'recommand_experts': recommand_experts,
        'recommand_skills': recommand_skills,
    }
