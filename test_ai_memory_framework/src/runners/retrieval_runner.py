from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

import requests

from src.experiment_protocol.ids import build_query_id
from src.experiment_protocol.io import write_json
from src.experiment_protocol.models import RetrievalRunRecord
from src.retrieval_strategies.base import BaseRetrievalStrategy


def normalize_response_item(raw_item: dict[str, Any], rank: int) -> dict[str, Any]:
    metadata = raw_item.get("metadata") or {}
    title = (
        raw_item.get("title")
        or raw_item.get("subject")
        or metadata.get("title")
        or raw_item.get("memory_type")
        or ""
    )
    content = (
        raw_item.get("content")
        or raw_item.get("episode")
        or raw_item.get("summary")
        or raw_item.get("memory")
        or raw_item.get("text")
        or ""
    )
    score = raw_item.get("score")
    memcell_event_ids = raw_item.get("memcell_event_id_list")
    if not isinstance(memcell_event_ids, list):
        memcell_event_ids = []
    memcell_original_data = raw_item.get("memcell_original_data")
    if not isinstance(memcell_original_data, list):
        memcell_original_data = []
    return {
        "rank": rank,
        "title": title,
        "content": content,
        "score": score,
        "memory_type": raw_item.get("memory_type") or metadata.get("memory_type"),
        "group_id": raw_item.get("group_id") or metadata.get("group_id"),
        "subject": raw_item.get("subject") or raw_item.get("title") or metadata.get("subject"),
        "summary": raw_item.get("summary") or metadata.get("summary") or "",
        "episode": raw_item.get("episode") or "",
        "importance_score": raw_item.get("importance_score"),
        "memcell": {
            "event_ids": memcell_event_ids,
            "original_data": memcell_original_data,
        },
        "raw_item": raw_item,
    }


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _build_ctx_window(turns: list[dict[str, Any]], query_turn_index: int, limit: int = 23) -> list[dict[str, Any]]:
    ctx = [turn for turn in turns if turn.get("turn_index", -1) < query_turn_index]
    return ctx[-limit:]


def _index_runtime_records(write_run: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        record["conversation_id"]: record
        for record in write_run.get("conversation_results", [])
        if record.get("conversation_id")
    }


def default_executor(framework: str, request_payload: dict[str, Any], runtime_record: dict[str, Any]) -> dict[str, Any]:
    if framework == "mem0":
        response = requests.post("http://localhost:1994/search", json=request_payload, timeout=30)
        response.raise_for_status()
        return response.json()
    if framework == "evermemos":
        response = requests.get("http://localhost:1995/api/v1/memories/search", params=request_payload, timeout=30)
        response.raise_for_status()
        return response.json()
    if framework == "memu":
        response = requests.post("http://localhost:18100/retrieve", json=request_payload, timeout=30)
        response.raise_for_status()
        return response.json()
    if framework == "memos":
        response = requests.post("http://localhost:18001/product/search", json=request_payload, timeout=30)
        response.raise_for_status()
        return response.json()
    if framework == "zep":
        response = requests.post("http://localhost:18002/sessions/search", json=request_payload, timeout=30)
        response.raise_for_status()
        return response.json()
    raise ValueError(f"unsupported framework: {framework}")


def _build_framework_request(
    framework: str,
    query_payload: dict[str, Any],
    runtime_record: dict[str, Any],
    limit: int,
) -> dict[str, Any]:
    if framework == "mem0":
        return {
            "query": query_payload["query_text"],
            "user_id": runtime_record["runtime_user_id"],
            "limit": limit,
        }
    if framework == "evermemos":
        payload = {
            "query": query_payload["query_text"],
            "group_id": runtime_record["group_id"],
            "limit": limit,
        }
        if "retrieve_method" in query_payload:
            payload["retrieve_method"] = query_payload["retrieve_method"]
        return payload
    if framework == "memu":
        payload = {
            "query": query_payload["query_text"],
            "user_id": runtime_record["runtime_user_id"],
            "limit": limit,
        }
        runtime_agent_id = runtime_record.get("runtime_agent_id")
        if runtime_agent_id:
            payload["agent_id"] = runtime_agent_id
        return payload
    if framework == "memos":
        return {
            "query": query_payload["query_text"],
            "user_id": runtime_record["runtime_user_id"],
            "session_id": runtime_record["runtime_session_id"],
            "mem_cube_id": runtime_record["mem_cube_id"],
            "limit": limit,
        }
    if framework == "zep":
        return {
            "query": query_payload["query_text"],
            "user_id": runtime_record["runtime_user_id"],
            "session_id": runtime_record["session_id"],
            "limit": limit,
        }
    raise ValueError(f"unsupported framework: {framework}")


def run_retrieval_matrix(
    conversation_splits_path: Path,
    write_runs_dir: Path,
    output_dir: Path,
    strategies: list[BaseRetrievalStrategy],
    executor: Callable[[str, dict[str, Any], dict[str, Any]], dict[str, Any]] = default_executor,
    limit: int = 5,
) -> dict[str, Any]:
    conversation_splits = _load_json(conversation_splits_path)
    conversations = {
        conversation["conversation_id"]: conversation
        for conversation in conversation_splits.get("conversations", [])
    }
    generated_files: list[str] = []

    for write_run_path in sorted(write_runs_dir.glob("*.json")):
        write_run = _load_json(write_run_path)
        experiment_unit = write_run["experiment_unit"]
        framework = write_run["framework"]
        runtime_records = _index_runtime_records(write_run)

        for strategy in strategies:
            results: list[dict[str, Any]] = []
            error_count = 0
            for conversation_id, conversation in conversations.items():
                runtime_record = runtime_records.get(conversation_id)
                if runtime_record is None:
                    continue
                turns = conversation.get("turns", [])
                for query_turn in conversation.get("query_turns", []):
                    if not strategy.supports_role(query_turn["role"]):
                        continue
                    ctx_window = _build_ctx_window(turns, query_turn["turn_index"])
                    query_payload = strategy.build_query_payload(query_turn, ctx_window)
                    request_payload = _build_framework_request(framework, query_payload, runtime_record, limit=limit)
                    started_at = time.perf_counter()
                    raw_response: dict[str, Any] | list[Any] | None = None
                    response_items: list[dict[str, Any]] = []
                    error: dict[str, Any] | None = None
                    try:
                        raw_response = executor(framework, request_payload, runtime_record)
                        raw_items = raw_response.get("results") if isinstance(raw_response, dict) else raw_response
                        if not isinstance(raw_items, list):
                            raw_items = []
                        response_items = [
                            normalize_response_item(item, rank=index)
                            for index, item in enumerate(raw_items, start=1)
                            if isinstance(item, dict)
                        ]
                    except Exception as exc:
                        error = {"type": exc.__class__.__name__, "message": str(exc)}
                        error_count += 1
                    timing_ms = round((time.perf_counter() - started_at) * 1000, 3)
                    record = RetrievalRunRecord(
                        query_id=build_query_id(
                            conversation_id,
                            strategy.strategy_id,
                            query_turn["turn_index"],
                            query_turn["role"],
                        ),
                        conversation_id=conversation_id,
                        strategy_id=strategy.strategy_id,
                        strategy_version=strategy.strategy_version,
                        query_role=query_turn["role"],
                        query_text=query_payload["query_text"],
                        query_turn_index=query_turn["turn_index"],
                        ctx_window=ctx_window,
                        request_payload=request_payload,
                        response_items=response_items,
                        raw_response=raw_response,
                        timing_ms=timing_ms,
                        error=error,
                    )
                    results.append(record.model_dump(mode="json"))

            target = output_dir / "retrieval_runs" / strategy.strategy_id / f"{experiment_unit}.json"
            write_json(
                target,
                {
                    "strategy_id": strategy.strategy_id,
                    "strategy_version": strategy.strategy_version,
                    "experiment_unit": experiment_unit,
                    "framework": framework,
                    "error_count": error_count,
                    "results": results,
                },
            )
            generated_files.append(str(target))

    return {"generated_files": generated_files}
