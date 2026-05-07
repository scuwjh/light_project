import json
import logging
import time
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException
from mem0.memory.request_timing import get_request_timing_snapshot, reset_request_timing, start_request_timing

from alerting import alert_manager
from config import conf
from log_support import bind_log_id, build_default_log_id, setup_logging
from mem0_runtime import runtime
from schema import (
    MemoryRequest,
    MemoryRetrieveRequest,
    MemoryRetrieveResponse,
    MemoryWriteResponse,
    TimelineCreateRequest,
    TimelineDeleteRequest,
    TimelineListRequest,
    TimelineListResponse,
    TimelineMutationResponse,
    TimelineUpdateRequest,
)


setup_logging()
logger = logging.getLogger(__name__)


def _dump_log_payload(payload) -> str:
    """把请求或响应统一转成便于落日志的 JSON 字符串。"""
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json")
    return json.dumps(payload, ensure_ascii=False)


def _log_chain_timing(api_name: str, total_duration_s: float) -> None:
    """输出一次请求内各个下游调用的耗时快照。"""
    timing_payload = get_request_timing_snapshot()
    timing_payload["request_total_duration_s"] = round(total_duration_s, 3)
    logger.info("%s chain timing=%s", api_name, _dump_log_payload(timing_payload))


def _alert_api_exception(api_name: str, req, exc: Exception) -> None:
    """对接口级 500 异常发限流告警。"""
    alert_manager.emit_exception(
        title="接口异常报警",
        exc=exc,
        dedupe_key=f"api:{api_name}:{type(exc).__name__}",
        scope_key=build_default_log_id(req, default_log_id=api_name),
        context={
            "api_name": api_name,
            "user_id": getattr(req, "user_id", None),
            "assistant_id": getattr(req, "assistant_id", None),
            "group_id": getattr(req, "group_id", None),
        },
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("light_memory startup")
    await alert_manager.startup()
    try:
        await runtime.startup()
    except Exception as exc:
        alert_manager.emit_exception(
            title="服务启动异常报警",
            exc=exc,
            dedupe_key=f"service:startup:{type(exc).__name__}",
            scope_key="startup",
            context={"stage": "runtime.startup"},
        )
        await alert_manager.shutdown()
        raise
    try:
        yield
    finally:
        logger.info("light_memory shutdown")
        try:
            await runtime.shutdown()
        except Exception as exc:
            alert_manager.emit_exception(
                title="服务关闭异常报警",
                exc=exc,
                dedupe_key=f"service:shutdown:{type(exc).__name__}",
                scope_key="shutdown",
                context={"stage": "runtime.shutdown"},
            )
            raise
        finally:
            await alert_manager.shutdown()


app = FastAPI(
    title="Light Memory API",
    version="0.1.0",
    description="轻量记忆服务，基于 mem0 提供 fact 记忆写入/检索和 timeline 管理能力。\n\n"
    "## 核心概念\n"
    "- **Fact 记忆**：从聊天消息中自动提取的事实性记忆，存储在向量库中，通过语义检索召回\n"
    "- **Timeline 记忆**：基于 fact 累积自动生成的时间线摘要，支持用户手动增删改\n"
    "- **记忆隔离**：以 `user_id + assistant_id + group_id` 为粒度隔离，同一用户与不同 Bot 的记忆互不干扰\n\n"
    "## 调用方式\n"
    "- 所有接口均为 POST JSON，Content-Type: application/json\n"
    "- 机器可读的 OpenAPI schema: `GET /openapi.json`",
    lifespan=lifespan,
)


@app.get("/health", summary="健康检查", tags=["系统"])
async def health() -> str:
    """返回服务健康状态，可用于负载均衡探活。"""
    return "I'm OK"


@app.post("/memory/write", response_model=MemoryWriteResponse, summary="写入记忆", tags=["Fact 记忆"])
@bind_log_id()
async def write_memory(req: MemoryRequest) -> MemoryWriteResponse:
    """从聊天消息中提取 fact 并写入向量库。

    **调用时机**：不应每条消息调用一次，而是在对话新增了 N 条消息后批量调用（推荐 N=10，具体场景可调整）。
    `msgs` 只需传本次新增、尚未提取过记忆的消息，不要重复传已处理的历史消息。

    处理流程：
    1. 使用 LLM 从 `msgs` 中提取事实性信息
    2. 与已有记忆比对去重/更新
    3. 写入向量库并返回新生成的记忆列表
    4. 若 timeline 功能已启用，同步尝试生成 timeline 摘要

    由于接口内部需要做多层记忆处理和外部大模型调用，接口耗时在20s左右，建议走异步非阻塞的形式调用。
    """
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info(
        "write request received user_id=%s assistant_id=%s group_id=%s msg_count=%s",
        req.user_id,
        req.assistant_id,
        req.group_id,
        len(req.msgs),
    )
    logger.info("write request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.write(req)
        duration_s = time.perf_counter() - started_at
        logger.info("write response body=%s", _dump_log_payload(resp))
        _log_chain_timing("write", duration_s)
        logger.info("write request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("write request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("memory_write", req, exc)
        logger.exception("write_memory failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


@app.post("/memory/retrieve", response_model=MemoryRetrieveResponse, summary="检索记忆", tags=["Fact 记忆"])
@bind_log_id()
async def retrieve_memory(req: MemoryRetrieveRequest) -> MemoryRetrieveResponse:
    """根据查询语义检索相关记忆。

    支持两种检索范围：
    - `session`：仅检索当前 user_id + assistant_id + group_id 会话的记忆
    - `user`：检索该用户与所有 Bot 的聊天记忆

    默认情况下应该是只检索session级别的隔离记忆。

    返回的 `formatted_prompt` 可直接注入 LLM 的 system/context 中使用。
    """
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info(
        "retrieve request received user_id=%s assistant_id=%s group_id=%s top_k=%s retrieve_range=%s retrieve_type=%s",
        req.user_id,
        req.assistant_id,
        req.group_id,
        req.top_k,
        req.retrieve_range,
        req.retrieve_type,
    )
    logger.info("retrieve request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.retrieve(req)
        duration_s = time.perf_counter() - started_at
        logger.info("retrieve response body=%s", _dump_log_payload(resp))
        _log_chain_timing("retrieve", duration_s)
        logger.info("retrieve request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("retrieve request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("memory_retrieve", req, exc)
        logger.exception("retrieve_memory failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


@app.post("/memory/raw-list", response_model=MemoryRetrieveResponse, summary="列出原始记忆", tags=["Fact 记忆"])
@bind_log_id()
async def raw_list_memory(req: MemoryRetrieveRequest) -> MemoryRetrieveResponse:
    """按过滤条件直接列出向量库中的原始记忆。

    这个接口复用 `/memory/retrieve` 的入参结构，但不会做语义检索：
    - `query` 和 `msgs` 会被忽略，仅使用 `user_id / assistant_id / group_id / retrieve_range / retrieve_type`
    - `top_k` 表示本次最多返回多少条原始记忆

    返回结果结构与 `/memory/retrieve` 保持一致，便于调用方低成本接入。
    """
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info(
        "raw list request received user_id=%s assistant_id=%s group_id=%s top_k=%s retrieve_range=%s retrieve_type=%s",
        req.user_id,
        req.assistant_id,
        req.group_id,
        req.top_k,
        req.retrieve_range,
        req.retrieve_type,
    )
    logger.info("raw list request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.raw_list(req)
        duration_s = time.perf_counter() - started_at
        logger.info("raw list response body=%s", _dump_log_payload(resp))
        _log_chain_timing("raw_list", duration_s)
        logger.info("raw list request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("raw list request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("memory_raw_list", req, exc)
        logger.exception("raw_list_memory failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


@app.post("/timeline-memory/list", response_model=TimelineListResponse, summary="查询 Timeline 列表", tags=["Timeline 记忆"])
@bind_log_id()
async def timeline_list(req: TimelineListRequest) -> TimelineListResponse:
    """分页查询 timeline 条目列表，按生成时间倒序排列。

    使用游标分页：将上一页响应中的 `next_cursor_generated_at` 和 `next_cursor_timeline_memory_id` 传入即可获取下一页。
    """
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info("timeline list request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.timeline_list(req)
        duration_s = time.perf_counter() - started_at
        logger.info("timeline list response body=%s", _dump_log_payload(resp))
        _log_chain_timing("timeline_list", duration_s)
        logger.info("timeline list request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("timeline list request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("timeline_list", req, exc)
        logger.exception("timeline_list failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


@app.post("/timeline-memory/create", response_model=TimelineMutationResponse, summary="手动创建 Timeline", tags=["Timeline 记忆"])
@bind_log_id()
async def timeline_create(req: TimelineCreateRequest) -> TimelineMutationResponse:
    """手动创建一条 timeline 条目（source_type 为 manual）。"""
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info("timeline create request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.timeline_create(req)
        duration_s = time.perf_counter() - started_at
        logger.info("timeline create response body=%s", _dump_log_payload(resp))
        _log_chain_timing("timeline_create", duration_s)
        logger.info("timeline create request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("timeline create request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("timeline_create", req, exc)
        logger.exception("timeline_create failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


@app.post("/timeline-memory/update", response_model=TimelineMutationResponse, summary="更新 Timeline", tags=["Timeline 记忆"])
@bind_log_id()
async def timeline_update(req: TimelineUpdateRequest) -> TimelineMutationResponse:
    """更新指定 timeline 条目的展示内容（display_content）。"""
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info("timeline update request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.timeline_update(req)
        duration_s = time.perf_counter() - started_at
        logger.info("timeline update response body=%s", _dump_log_payload(resp))
        _log_chain_timing("timeline_update", duration_s)
        logger.info("timeline update request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("timeline update request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("timeline_update", req, exc)
        logger.exception("timeline_update failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


@app.post("/timeline-memory/delete", response_model=TimelineMutationResponse, summary="删除 Timeline", tags=["Timeline 记忆"])
@bind_log_id()
async def timeline_delete(req: TimelineDeleteRequest) -> TimelineMutationResponse:
    """删除指定 timeline 条目。删除后不可恢复。"""
    started_at = time.perf_counter()
    timing_token = start_request_timing()
    logger.info("timeline delete request body=%s", _dump_log_payload(req))
    try:
        resp = await runtime.timeline_delete(req)
        duration_s = time.perf_counter() - started_at
        logger.info("timeline delete response body=%s", _dump_log_payload(resp))
        _log_chain_timing("timeline_delete", duration_s)
        logger.info("timeline delete request finished duration_s=%.3f", duration_s)
        return resp
    except ValueError as exc:
        logger.warning("timeline delete request invalid: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _alert_api_exception("timeline_delete", req, exc)
        logger.exception("timeline_delete failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        reset_request_timing(timing_token)


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=conf.server.host,
        port=int(conf.server.port),
        log_level=str(conf.server.log_level).lower(),
        workers=1,
        log_config=None,
    )
