"""完整顾问回复接口"""
import logging
import time

from fastapi import APIRouter, BackgroundTasks

from api.middleware.request_id import get_request_id
from api.schemas.request import AdvisorRequest
from api.schemas.response import AdvisorResponse
from main import run_advisor

router = APIRouter()


async def send_log(log_id: str, request: dict, response: dict, **kwargs):
    """后台任务：发送日志到数据平台"""
    from api_config.settings import config

    if not config.logging.get("enable_report", False):
        return

    import httpx

    url = config.logging.report_url

    try:
        log_data = {
            "log_id": log_id,
            "service": "psychic_agent_bot",
            "request": request,
            "response": response,
            **kwargs,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(url, json=log_data)
    except Exception as e:
        logging.error(f"Send log error: {e}")


@router.post("/advisor/reply", response_model=AdvisorResponse)
async def advisor_reply(req: AdvisorRequest, background_tasks: BackgroundTasks):
    """
    完整顾问回复接口

    执行完整的 LangGraph 工作流，返回最终的顾问回复
    """
    start = time.time()
    log_id = req.log_id or get_request_id()

    logging.info(f"advisor_reply request, log_id: {log_id}, req: {req.model_dump()}")

    # 转换历史消息格式
    history = [
        {
            "from_user": m.from_user,
            "text": m.text,
            "is_easy": m.is_easy,
        }
        for m in req.history
    ]

    # 调用核心逻辑
    result = await run_advisor(
        order_id=req.order_id,
        star_name=req.star_name,
        product=req.product,
        order_duration_ts_ms=req.order_duration_ts_ms,
        last_rush_ts_ms=req.last_rush_ts_ms,
        summary=req.summary,
        history=history,
        request_id=log_id,
    )

    duration_ms = int((time.time() - start) * 1000)

    # 构建响应
    response = AdvisorResponse(
        log_id=result["request_id"],
        final_response=result["final_response"],
        selected_expert=result["selected_expert"],
        selected_skills=result.get("selected_skills", []),
        model_info="",  # TODO: 从 result 中提取
        duration_ms=duration_ms,
        check_passed=result.get("check_passed", True),
        check_errors=result.get("check_errors", []),
    )

    # 后台任务：发送日志
    background_tasks.add_task(
        send_log,
        log_id,
        req.model_dump(),
        response.model_dump(),
        order_id=req.order_id,
        channel=req.channel,
    )

    logging.info(f"advisor_reply response, log_id: {log_id}, duration: {duration_ms}ms")
    return response
