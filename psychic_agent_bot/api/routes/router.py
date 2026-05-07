"""路由判断接口"""
import logging
import time

from fastapi import APIRouter

from api.middleware.request_id import get_request_id
from api.schemas.request import RouterRequest
from api.schemas.response import RouterResponse
from state import GraphState

router = APIRouter()


@router.post("/router/predict", response_model=RouterResponse)
async def router_predict(req: RouterRequest):
    """
    路由判断接口

    仅执行路由判断，不生成完整回复（用于调试或特殊场景）
    """
    start = time.time()
    log_id = req.log_id or get_request_id()

    logging.info(f"router_predict request, log_id: {log_id}")

    # 转换历史消息格式
    history = [
        {"from_user": m.from_user, "text": m.text, "is_easy": m.is_easy} for m in req.history
    ]

    # 创建初始状态（转换为字典）
    initial_state = {
        "star_name": req.star_name,
        "product": req.product,
        "order_duration_ts_ms": req.order_duration_ts_ms,
        "last_rush_ts_ms": req.last_rush_ts_ms,
        "summary": req.summary,
        "history": history,
        "messages": [],
    }

    # 只执行到 router 节点
    from nodes import program_guard_node, router_node

    # 执行 program_guard_node 并合并结果
    guard_result = await program_guard_node(initial_state)
    state = {**initial_state, **guard_result}

    # 执行 router_node 并合并结果
    router_result = await router_node(state)
    state = {**state, **router_result}

    duration_ms = int((time.time() - start) * 1000)

    # 转换 router_output 为字典
    router_output = state.get("router_output")
    if router_output and hasattr(router_output, "model_dump"):
        router_output = router_output.model_dump()

    response = RouterResponse(
        log_id=log_id,
        selected_expert=state.get("selected_expert", ""),
        force_expert=state.get("force_expert", ""),
        router_output=router_output,
        duration_ms=duration_ms,
    )

    logging.info(
        f"router_predict response, log_id: {log_id}, expert: {response.selected_expert}"
    )
    return response
