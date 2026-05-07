from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from src.benchmark_models import (
    BenchmarkReport,
    ConversationBenchmarkResult,
    FrameworkRun,
    PreparedCaseRecord,
    QueryBenchmarkResult,
    WriteRunSummary,
)
from src.experiment_protocol.ids import build_query_id
from src.runners.retrieval_runner import normalize_response_item


def build_prepared_bundle(dataset_bundle: dict[str, Any]) -> dict[str, Any]:
    dataset_manifest = dataset_bundle.get("dataset_manifest", {})
    conversations = dataset_bundle.get("conversation_splits", {}).get("conversations", [])
    cases = [
        PreparedCaseRecord(
            conversation_id=conversation["conversation_id"],
            source_row_index=conversation["source_row_index"],
            turns=conversation.get("turns", []),
            train_turns=conversation.get("train_turns", []),
            retrieval_pool_turns=conversation.get("retrieval_pool_turns", []),
            query_turns=conversation.get("query_turns", []),
            stats=conversation.get("stats", {}),
        ).model_dump(mode="json")
        for conversation in conversations
    ]
    return {
        "source_file": dataset_manifest.get("source_file", ""),
        "generated_at": dataset_manifest.get("generated_at", ""),
        "dataset_manifest": dataset_manifest,
        "cases": cases,
    }


def build_ctx_window(turns: list[dict[str, Any]], query_turn_index: int, limit: int = 23) -> list[dict[str, Any]]:
    ctx = [turn for turn in turns if turn.get("turn_index", -1) < query_turn_index]
    return ctx[-limit:]


def build_query_payload(
    query_mode: str,
    query_turn: dict[str, Any],
    ctx_window: list[dict[str, Any]],
) -> dict[str, Any]:
    query_text = str(query_turn.get("content", "")).strip()
    if query_mode == "query_only":
        return {"query_mode": query_mode, "query_text": query_text}
    if query_mode == "ctx_plus_query":
        ctx_lines = [f'{item.get("role", "unknown")}: {item.get("content", "")}'.strip() for item in ctx_window]
        ctx_text = "\n".join(ctx_lines).strip()
        if ctx_text:
            query_text = f"CTX:\n{ctx_text}\n\nQUERY:\n{query_text}"
        else:
            query_text = f"CTX:\n\nQUERY:\n{query_text}"
        return {"query_mode": query_mode, "query_text": query_text}
    raise ValueError(f"unsupported query mode: {query_mode}")


def _index_runtime_records(write_result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        record["conversation_id"]: record
        for record in write_result.get("conversation_results", [])
        if record.get("conversation_id")
    }


def _build_framework_request(
    framework: str,
    query_payload: dict[str, Any],
    runtime_record: dict[str, Any],
    limit: int,
) -> dict[str, Any]:
    request_payload = {"query": query_payload["query_text"], "limit": limit}
    if framework == "mem0":
        request_payload["user_id"] = runtime_record["runtime_user_id"]
        return request_payload
    if framework == "evermemos":
        request_payload["group_id"] = runtime_record["group_id"]
        return request_payload
    if framework == "memu":
        request_payload["user_id"] = runtime_record["runtime_user_id"]
        runtime_agent_id = runtime_record.get("runtime_agent_id")
        if runtime_agent_id:
            request_payload["agent_id"] = runtime_agent_id
        return request_payload
    if framework == "memos":
        request_payload["user_id"] = runtime_record["runtime_user_id"]
        request_payload["session_id"] = runtime_record["runtime_session_id"]
        request_payload["mem_cube_id"] = runtime_record["mem_cube_id"]
        return request_payload
    if framework == "zep":
        request_payload["user_id"] = runtime_record["runtime_user_id"]
        request_payload["session_id"] = runtime_record["session_id"]
        return request_payload
    return request_payload


def _extract_raw_items(raw_response: dict[str, Any] | list[Any] | None) -> list[dict[str, Any]]:
    def flatten_grouped_items(items: list[Any]) -> list[dict[str, Any]]:
        flattened: list[dict[str, Any]] = []
        for item in items:
            if isinstance(item, dict):
                dict_values = list(item.values())
                if len(item) == 1 and dict_values and isinstance(dict_values[0], list):
                    flattened.extend(candidate for candidate in dict_values[0] if isinstance(candidate, dict))
                    continue
                flattened.append(item)
        return flattened

    def get_group_list(entries: Any, group_index: int, group_id: str) -> list[Any]:
        if not isinstance(entries, list) or group_index >= len(entries):
            return []
        entry = entries[group_index]
        if isinstance(entry, dict):
            value = entry.get(group_id)
            if isinstance(value, list):
                return value
        return []

    def flatten_result_block(result_block: dict[str, Any]) -> list[dict[str, Any]]:
        memories = result_block.get("memories")
        if not isinstance(memories, list):
            return []

        scores = result_block.get("scores")
        original_data = result_block.get("original_data")
        importance_scores = result_block.get("importance_scores")
        flattened: list[dict[str, Any]] = []

        for group_index, group_item in enumerate(memories):
            if not isinstance(group_item, dict) or len(group_item) != 1:
                if isinstance(group_item, dict):
                    flattened.append(group_item)
                continue

            group_id, group_memories = next(iter(group_item.items()))
            if not isinstance(group_memories, list):
                continue

            group_scores = get_group_list(scores, group_index, group_id)
            group_original_data = get_group_list(original_data, group_index, group_id)
            importance_score = None
            if isinstance(importance_scores, list) and group_index < len(importance_scores):
                importance_score = importance_scores[group_index]

            for memory_index, candidate in enumerate(group_memories):
                if not isinstance(candidate, dict):
                    continue
                enriched = dict(candidate)
                enriched.setdefault("group_id", group_id)
                if memory_index < len(group_scores) and "score" not in enriched:
                    enriched["score"] = group_scores[memory_index]
                if group_original_data and "memcell_original_data" not in enriched:
                    enriched["memcell_original_data"] = group_original_data
                if importance_score is not None and "importance_score" not in enriched:
                    enriched["importance_score"] = importance_score
                flattened.append(enriched)
        return flattened

    if isinstance(raw_response, list):
        return flatten_grouped_items(raw_response)
    if not isinstance(raw_response, dict):
        return []
    results = raw_response.get("results")
    if isinstance(results, list):
        return flatten_grouped_items(results)
    result_block = raw_response.get("result")
    if isinstance(result_block, dict):
        flattened = flatten_result_block(result_block)
        if flattened:
            return flattened
        memories = result_block.get("memories")
        if isinstance(memories, list):
            return flatten_grouped_items(memories)
    return []


def run_write_pass(
    cases: list[dict[str, Any]],
    adapter: Any,
    progress_callback: Callable[[int, int], None] | None = None,
    max_workers: int = 1,
    result_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    adapter.check_ready()
    errors: list[dict[str, Any]] = []
    total = len(cases)
    max_workers = max(1, min(max_workers, total or 1))
    prepare_write = getattr(adapter, "prepare_write", None)
    if callable(prepare_write):
        prepare_write()

    def build_failed_result(case: dict[str, Any], exc: Exception, stage: str) -> dict[str, Any]:
        return {
            "row_index": case.get("row_index", case.get("source_row_index")),
            "conversation_id": case.get("conversation_id"),
            "dataset_unique_id": case.get("dataset_unique_id"),
            "runtime_user_id": None,
            "input_count": 0,
            "added_count": 0,
            "error_count": 1,
            "errors": [f"{stage}:{type(exc).__name__}:{exc}"],
            "write_events": [],
        }

    def apply_result_callback(result: dict[str, Any]) -> dict[str, Any]:
        if result_callback is None:
            return result
        try:
            result_callback(result)
        except Exception as exc:  # noqa: BLE001
            post_errors = list(result.get("post_errors", []))
            post_errors.append(f"checkpoint:{type(exc).__name__}:{exc}")
            result["post_error_count"] = len(post_errors)
            result["post_errors"] = post_errors[:50]
        return result

    def write_one(case: dict[str, Any]) -> dict[str, Any]:
        try:
            result = adapter.write_conversation(case)
        except Exception as exc:  # noqa: BLE001
            return apply_result_callback(build_failed_result(case, exc, "write"))
        capture_write_result = getattr(adapter, "capture_write_result", None)
        if callable(capture_write_result):
            try:
                snapshot = capture_write_result(result)
                if isinstance(snapshot, dict) and snapshot:
                    result = {**result, **snapshot}
            except Exception as exc:  # noqa: BLE001
                result = {
                    **result,
                    "post_error_count": 1,
                    "post_errors": [f"capture_write_result:{type(exc).__name__}:{exc}"],
                    "stored_memory_snapshot": [],
                    "stored_memory_snapshot_status": "error",
                }
        return apply_result_callback(result)

    indexed_results: list[dict[str, Any] | None] = [None] * total
    completed = 0
    if max_workers == 1:
        for index, case in enumerate(cases):
            indexed_results[index] = write_one(case)
            completed += 1
            if progress_callback is not None:
                progress_callback(completed, total)
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {executor.submit(write_one, case): index for index, case in enumerate(cases)}
            for future in as_completed(future_map):
                index = future_map[future]
                try:
                    indexed_results[index] = future.result()
                except Exception as exc:  # noqa: BLE001
                    indexed_results[index] = apply_result_callback(build_failed_result(cases[index], exc, "future"))
                completed += 1
                if progress_callback is not None:
                    progress_callback(completed, total)

    conversation_results = [result for result in indexed_results if isinstance(result, dict)]
    for result in conversation_results:
        merged_errors: list[str] = []
        if result.get("error_count"):
            merged_errors.extend(result.get("errors", []))
        if result.get("post_error_count"):
            merged_errors.extend(result.get("post_errors", []))
        if merged_errors:
            errors.append(
                {
                    "conversation_id": result.get("conversation_id"),
                    "row_index": result.get("row_index"),
                    "errors": merged_errors[:50],
                }
            )
    return WriteRunSummary(
        framework=adapter.framework,
        model_name=adapter.model_name,
        ingest_mode=adapter.ingest_mode,
        run_prefix=getattr(adapter, "run_prefix", None),
        run_label=getattr(adapter, "run_label", None),
        conversation_results=conversation_results,
        errors=errors,
    ).model_dump(mode="json")


def run_retrieve_pass(
    cases: list[dict[str, Any]],
    write_result: dict[str, Any],
    adapter: Any,
    query_mode: str,
    limit: int = 5,
    progress_callback: Callable[[int, int], None] | None = None,
) -> list[dict[str, Any]]:
    adapter.check_ready()
    framework = write_result.get("framework", getattr(adapter, "framework", ""))
    runtime_records = _index_runtime_records(write_result)
    total_queries = sum(len(case.get("query_turns", [])) for case in cases if case.get("conversation_id") in runtime_records)
    completed = 0
    results: list[dict[str, Any]] = []

    for case in cases:
        conversation_id = case.get("conversation_id")
        runtime_record = runtime_records.get(conversation_id)
        if runtime_record is None:
            continue

        query_results: list[dict[str, Any]] = []
        turns = case.get("turns", [])
        for query_turn in case.get("query_turns", []):
            ctx_window = build_ctx_window(turns, int(query_turn.get("turn_index", -1)))
            query_payload = build_query_payload(query_mode, query_turn, ctx_window)
            request_payload = _build_framework_request(framework, query_payload, runtime_record, limit=limit)
            started_at = time.perf_counter()
            raw_response: dict[str, Any] | list[Any] | None = None
            response_items: list[dict[str, Any]] = []
            error: dict[str, Any] | None = None
            try:
                raw_response = adapter.retrieve(runtime_record, request_payload)
                response_items = [
                    normalize_response_item(item, rank=index)
                    for index, item in enumerate(_extract_raw_items(raw_response), start=1)
                ]
            except Exception as exc:  # noqa: BLE001
                error = {"type": exc.__class__.__name__, "message": str(exc)}
            timing_ms = round((time.perf_counter() - started_at) * 1000, 3)
            query_result = QueryBenchmarkResult(
                query_id=build_query_id(
                    conversation_id,
                    query_mode,
                    int(query_turn.get("turn_index", -1)),
                    str(query_turn.get("role", "user")),
                ),
                conversation_id=conversation_id,
                query_mode=query_mode,
                query_role=query_turn.get("role"),
                query_text=query_payload["query_text"],
                query_turn_index=query_turn.get("turn_index"),
                ctx_window=ctx_window,
                request_payload=request_payload,
                response_items=response_items,
                raw_response=raw_response,
                timing_ms=timing_ms,
                error=error,
            )
            query_results.append(query_result.model_dump(mode="json"))
            completed += 1
            if progress_callback is not None:
                progress_callback(completed, total_queries)

        results.append(
            ConversationBenchmarkResult(
                conversation_id=conversation_id,
                runtime_record=runtime_record,
                query_results=[QueryBenchmarkResult.model_validate(item) for item in query_results],
            ).model_dump(mode="json")
        )
    return results


def build_framework_report(
    framework: str,
    model_name: str,
    ingest_mode: str,
    run_prefix: str | None,
    run_label: str | None,
    write_summary: dict[str, Any] | None,
    conversations: list[dict[str, Any]],
) -> dict[str, Any]:
    return FrameworkRun(
        framework=framework,
        model_name=model_name,
        ingest_mode=ingest_mode,
        run_prefix=run_prefix,
        run_label=run_label,
        write_summary=WriteRunSummary.model_validate(write_summary) if write_summary is not None else None,
        conversations=[ConversationBenchmarkResult.model_validate(item) for item in conversations],
    ).model_dump(mode="json")


def build_benchmark_report(source_file: str, config: dict[str, Any], framework_runs: list[dict[str, Any]]) -> dict[str, Any]:
    generated_at = config.get("generated_at") or ""
    return BenchmarkReport(
        source_file=source_file,
        generated_at=generated_at,
        config=config,
        framework_runs=[FrameworkRun.model_validate(item) for item in framework_runs],
    ).model_dump(mode="json")
