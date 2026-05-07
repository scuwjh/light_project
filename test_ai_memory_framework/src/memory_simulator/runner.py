from __future__ import annotations

import ast
import backoff
import hashlib
import json
import os
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

import click
import requests
from tqdm import tqdm

from src.experiment_protocol.io import write_json
from src.fact_prompt_lab.runner import (
    append_jsonl,
    build_openai_response_fn,
    build_prompt_messages,
    extract_json_candidate,
    file_md5,
    load_jsonl_rows,
    load_prompt_spec,
    parse_facts_response,
    safe_slug,
)
from src.fact_prompt_lab.schema import PromptSpec
from src.memory_simulator.memory_state import MemoryState
from src.memory_simulator.retriever import retrieve_top_memories
from src.memory_simulator.schema import SimulationCase, SimulationRoundResult
from src.memory_simulator.update_prompt import build_update_memory_prompt
from src.shared_env import load_root_env


LLMResponseFn = Callable[[list[dict[str, str]]], Any]
EmbeddingFn = Callable[[list[str]], list[list[float]]]
DEFAULT_EMBEDDING_URL = "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
DEFAULT_EMBEDDING_MODEL = "text-embedding-v4"
JSON_PARSE_MAX_TRIES = 3
DEFAULT_MEMORY_SIMULATOR_REQUEST_CONFIG = {
    "temperature": 1.0,
    "top_p": 0.95,
    "top_k": 20,
    "min_p": 0.0,
    "max_tokens": 8192,
    "presence_penalty": 1.5,
    "repetition_penalty": 1.0,
}
DEFAULT_MEMORY_API_TIMEOUT_SEC = 180
DEFAULT_LLM_LOG_POLL_TIMEOUT_SEC = 30.0
DEFAULT_LLM_LOG_POLL_INTERVAL_SEC = 0.2


load_root_env()


@dataclass(frozen=True)
class SimulationRunIdentity:
    run_key: str
    run_token: str
    input_fingerprint: str
    fact_prompt_md5: str
    update_prompt_md5: str
    request_config_token: str
    results_file: Path
    summary_file: Path
    errors_file: Path


def infer_data_source_from_input_file(input_file: Path) -> str:
    normalized_name = input_file.name.strip().lower()
    if "accursh" in normalized_name:
        return "accursh"
    if "chaiting" in normalized_name:
        return "chaiting"
    return "unknown"


def load_update_prompt_spec(update_prompt_file: Path | None, update_prompt_name: str | None = None) -> PromptSpec:
    if update_prompt_file is None:
        raise ValueError("update_prompt_file 不能为空；请传入仓库内的 update prompt 文件。")
    return load_prompt_spec(update_prompt_file, prompt_name=update_prompt_name)


def build_simulation_run_identity(
    *,
    input_file: Path,
    input_fingerprint: str | None,
    fact_prompt_spec: PromptSpec,
    update_prompt_spec: PromptSpec,
    fact_prompt_file: Path,
    update_prompt_file: Path | None,
    model_name: str,
    output_dir: Path,
    request_config: dict[str, Any] | None = None,
) -> SimulationRunIdentity:
    """为一组 simulator 运行参数生成稳定的身份标识和产物路径。

    这里把输入文件、prompt 内容、模型名和请求参数一起哈希，保证同一组配置
    的结果文件路径稳定可复用，也方便 resume 和后续排查。

    Args:
        input_file: 本次 simulator 读取的原始输入文件。
        fact_prompt_spec: 已加载的 fact prompt 规格。
        update_prompt_spec: 已加载的 update prompt 规格。
        fact_prompt_file: fact prompt 文件路径。
        update_prompt_file: update prompt 文件路径；为空时表示走默认 prompt。
        model_name: 结果归档用的模型名。
        output_dir: 结果输出根目录。
        request_config: 本次请求的采样参数和兼容接口扩展参数。

    Returns:
        SimulationRunIdentity: 包含 run token、哈希值和各类产物文件路径。
    """
    effective_input_fingerprint = input_fingerprint or file_md5(input_file)
    fact_prompt_md5 = hashlib.md5(fact_prompt_spec.prompt_text.encode("utf-8")).hexdigest()
    update_prompt_md5 = hashlib.md5(update_prompt_spec.prompt_text.encode("utf-8")).hexdigest()
    update_file_name = update_prompt_file.name if update_prompt_file is not None else "official_update"
    normalized_request_config = request_config or {}
    request_config_text = json.dumps(normalized_request_config, ensure_ascii=False, sort_keys=True)
    request_config_token = hashlib.md5(request_config_text.encode("utf-8")).hexdigest()[:8]
    run_key = (
        f"{effective_input_fingerprint}:{fact_prompt_file.name}:{fact_prompt_md5}:{update_file_name}:{update_prompt_md5}:"
        f"{model_name}:{request_config_text}"
    )
    token = hashlib.md5(run_key.encode("utf-8")).hexdigest()[:12]
    run_token = (
        f"{safe_slug(fact_prompt_spec.prompt_name, 'fact')}__{safe_slug(update_prompt_spec.prompt_name, 'update')}__"
        f"{safe_slug(model_name, 'model')}__{effective_input_fingerprint[:8]}__{request_config_token}__{token}"
    )
    return SimulationRunIdentity(
        run_key=run_key,
        run_token=run_token,
        input_fingerprint=effective_input_fingerprint,
        fact_prompt_md5=fact_prompt_md5,
        update_prompt_md5=update_prompt_md5,
        request_config_token=request_config_token,
        results_file=output_dir / "results" / f"{run_token}.jsonl",
        summary_file=output_dir / "runs" / f"{run_token}.json",
        errors_file=output_dir / "runs" / f"{run_token}__errors.jsonl",
    )


def build_memory_simulator_request_config(
    *,
    allow_chat_template_kwargs: bool = False,
    allow_extra_body_enable_thinking: bool = False,
    enable_think: bool | None = None,
) -> dict[str, Any]:
    """构造 memory simulator 的 LLM 请求参数。

    顶层采样参数固定写死，保证不同轮次/不同模型对比时请求口径一致。
    只有在直连本地 vLLM 时，才额外透传 vLLM 扩展参数，避免污染普通 OpenAI 兼容网关。
    """
    request_config = dict(DEFAULT_MEMORY_SIMULATOR_REQUEST_CONFIG)
    if allow_chat_template_kwargs:
        request_config["chat_template_kwargs"] = {"enable_thinking": bool(enable_think)}
    elif allow_extra_body_enable_thinking:
        request_config["extra_body"] = {"enable_thinking": bool(enable_think)}
    return request_config


def resolve_embedding_credentials() -> tuple[str, str, str]:
    api_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 DASHSCOPE_API_KEY，无法运行 embedding 召回。")
    url = os.environ.get("DASHSCOPE_EMBEDDING_URL", DEFAULT_EMBEDDING_URL).strip() or DEFAULT_EMBEDDING_URL
    model = os.environ.get("DASHSCOPE_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL).strip() or DEFAULT_EMBEDDING_MODEL
    return api_key, url, model


def build_dashscope_embedding_fn(timeout_sec: int = 120) -> EmbeddingFn:
    api_key, url, model = resolve_embedding_credentials()
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def embed_texts(texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = requests.post(
            url,
            json={"model": model, "input": {"texts": texts}},
            headers=headers,
            timeout=timeout_sec,
        )
        response.raise_for_status()
        payload = response.json()
        embeddings = payload.get("output", {}).get("embeddings", [])
        return [[float(item) for item in embedding.get("embedding", [])] for embedding in embeddings]

    return embed_texts


def build_debug_embedding_fn(dim: int = 8) -> EmbeddingFn:
    def embed_texts(texts: list[str]) -> list[list[float]]:
        rows: list[list[float]] = []
        for text in texts:
            digest = hashlib.md5(text.encode("utf-8")).digest()
            rows.append([round(byte / 255.0, 6) for byte in digest[:dim]])
        return rows

    return embed_texts


def embed_text_with_cache(text: str, *, embedding_fn: EmbeddingFn, cache: dict[str, list[float]]) -> list[float]:
    normalized_text = text.strip()
    if not normalized_text:
        return []
    cached_embedding = cache.get(normalized_text)
    if cached_embedding is not None:
        return list(cached_embedding)
    embeddings = embedding_fn([normalized_text])
    if not embeddings:
        raise RuntimeError("embedding 服务未返回结果。")
    cache[normalized_text] = list(embeddings[0])
    return list(cache[normalized_text])


def embed_texts_with_cache(
    texts: list[str],
    *,
    embedding_fn: EmbeddingFn,
    cache: dict[str, list[float]],
) -> list[list[float]]:
    return [embed_text_with_cache(text, embedding_fn=embedding_fn, cache=cache) for text in texts]


def build_debug_fact_response_fn() -> LLMResponseFn:
    def call(messages: list[dict[str, str]]) -> dict[str, Any]:
        user_content = messages[-1]["content"] if messages else ""
        lines = [line.strip() for line in user_content.splitlines() if line.strip()]
        facts = [line for line in lines[1:3]] or ["DEBUG_FACT"]
        return {"content": json.dumps({"facts": facts}, ensure_ascii=False), "usage": {"mode": "debug_fact"}}

    return call


def build_debug_update_response_fn() -> LLMResponseFn:
    def call(messages: list[dict[str, str]]) -> dict[str, Any]:
        prompt_text = messages[-1]["content"] if messages else ""
        fact_block = _extract_fenced_block_after_anchor(prompt_text, "The new retrieved facts are mentioned in the triple backticks.")
        if fact_block:
            facts = _parse_python_or_json_list(fact_block)
        else:
            facts = []
        old_memory_block = _extract_fenced_block_after_anchor(prompt_text, "Below is the current content of my memory")
        old_memories = _parse_python_or_json_list(old_memory_block) if old_memory_block else []
        actions: list[dict[str, Any]] = []
        if isinstance(old_memories, list) and old_memories:
            first = old_memories[0]
            for index, fact in enumerate(facts):
                if index == 0:
                    actions.append(
                        {
                            "id": str(first.get("id", "0")),
                            "text": str(fact),
                            "event": "UPDATE",
                            "old_memory": str(first.get("text", "")),
                        }
                    )
                else:
                    actions.append({"text": str(fact), "event": "ADD"})
        else:
            actions = [{"text": str(fact), "event": "ADD"} for fact in facts]
        return {"content": json.dumps({"memory": actions}, ensure_ascii=False), "usage": {"mode": "debug_update"}}

    return call


def _parse_python_or_json_list(content: str) -> list[Any]:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = ast.literal_eval(content)
    return parsed if isinstance(parsed, list) else []

def _extract_fenced_block_after_anchor(content: str, anchor: str) -> str | None:
    anchor_index = content.find(anchor)
    if anchor_index < 0:
        return None
    tail = content[anchor_index:]
    match = re.search(r"```(?:json)?\s*(.*?)```", tail, flags=re.DOTALL)
    if not match:
        return None
    return match.group(1).strip()


def parse_update_response(content: str) -> list[dict[str, Any]]:
    if not content.strip():
        return []
    payload = json.loads(extract_json_candidate(content))
    actions = payload.get("memory", [])
    if not isinstance(actions, list):
        return []
    return [dict(item) for item in actions if isinstance(item, dict)]


def normalize_llm_response(response: Any) -> tuple[str, dict[str, Any] | None]:
    raw_response = ""
    usage: dict[str, Any] | None = None
    if isinstance(response, dict):
        raw_response = str(response.get("content", ""))
        usage_value = response.get("usage")
        if isinstance(usage_value, dict):
            usage = dict(usage_value)
    else:
        raw_response = str(response)
    return raw_response, usage


def build_retryable_fact_parser(
    *,
    fact_response_fn: LLMResponseFn,
    fact_messages: list[dict[str, str]],
) -> Callable[[], tuple[str, dict[str, Any] | None, list[str]]]:
    @backoff.on_exception(backoff.expo, json.JSONDecodeError, max_tries=JSON_PARSE_MAX_TRIES)
    def parse_with_retry() -> tuple[str, dict[str, Any] | None, list[str]]:
        response = fact_response_fn(fact_messages)
        raw_response, usage = normalize_llm_response(response)
        facts = parse_facts_response(raw_response)
        return raw_response, usage, facts

    return parse_with_retry


def build_retryable_update_parser(
    *,
    update_response_fn: LLMResponseFn,
    update_messages: list[dict[str, str]],
) -> Callable[[], tuple[str, dict[str, Any] | None, list[dict[str, Any]]]]:
    @backoff.on_exception(backoff.expo, json.JSONDecodeError, max_tries=JSON_PARSE_MAX_TRIES)
    def parse_with_retry() -> tuple[str, dict[str, Any] | None, list[dict[str, Any]]]:
        response = update_response_fn(update_messages)
        raw_response, usage = normalize_llm_response(response)
        actions = parse_update_response(raw_response)
        return raw_response, usage, actions

    return parse_with_retry


def build_error_detail(exc: Exception) -> dict[str, Any] | None:
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        response = exc.response
        payload: dict[str, Any] = {
            "exception_type": type(exc).__name__,
            "status_code": response.status_code,
            "url": response.url,
        }
        response_text = ""
        try:
            response_text = response.text
        except Exception:  # noqa: BLE001
            response_text = ""
        if response_text:
            payload["response_text"] = response_text[:20000]
            try:
                payload["response_json"] = response.json()
            except ValueError:
                pass
        return payload
    return {"exception_type": type(exc).__name__, "message": str(exc)}


def build_completed_case_ids(results_file: Path, expected_round_count_by_case: dict[str, int]) -> set[str]:
    latest_rows_by_case_round = _build_latest_rows_by_case_round(load_jsonl_rows(results_file))
    return _build_completed_case_ids_from_latest_rows(latest_rows_by_case_round, expected_round_count_by_case)


def _build_latest_rows_by_case_round(rows: list[dict[str, Any]]) -> dict[tuple[str, int], dict[str, Any]]:
    latest_rows_by_case_round: dict[tuple[str, int], dict[str, Any]] = {}
    for row in rows:
        case_id = str(row.get("case_id", "")).strip()
        round_index = int(row.get("round_index", 0))
        if not case_id or round_index <= 0:
            continue
        latest_rows_by_case_round[(case_id, round_index)] = row
    return latest_rows_by_case_round


def _build_completed_case_ids_from_latest_rows(
    latest_rows_by_case_round: dict[tuple[str, int], dict[str, Any]],
    expected_round_count_by_case: dict[str, int],
) -> set[str]:
    round_rows_by_case: dict[str, dict[int, dict[str, Any]]] = {}
    for (case_id, round_index), row in latest_rows_by_case_round.items():
        round_rows_by_case.setdefault(case_id, {})[round_index] = row
    completed_case_ids: set[str] = set()
    for case_id, expected_round_count in expected_round_count_by_case.items():
        round_rows = round_rows_by_case.get(case_id, {})
        if len(round_rows) < expected_round_count:
            continue
        if any(row.get("error") for row in round_rows.values()):
            continue
        completed_case_ids.add(case_id)
    return completed_case_ids


def _prepare_simulation_results_for_resume(
    results_file: Path, expected_round_count_by_case: dict[str, int],
) -> tuple[set[str], dict[str, list[dict[str, Any]]]]:
    if not results_file.exists():
        return set(), {}
    existing_rows = load_jsonl_rows(results_file)
    target_case_ids = set(expected_round_count_by_case)
    passthrough_rows = [row for row in existing_rows if str(row.get("case_id", "")).strip() not in target_case_ids]
    latest_rows_by_case_round = _build_latest_rows_by_case_round(existing_rows)
    completed_case_ids = _build_completed_case_ids_from_latest_rows(latest_rows_by_case_round, expected_round_count_by_case)

    # 收集可恢复的 case：有 llm_log_parse 超时错误但 write_api_response 存在
    round_rows_by_case: dict[str, dict[int, dict[str, Any]]] = {}
    for (case_id, round_index), row in latest_rows_by_case_round.items():
        round_rows_by_case.setdefault(case_id, {})[round_index] = row

    recoverable_prior_results: dict[str, list[dict[str, Any]]] = {}
    for case_id in target_case_ids:
        if case_id in completed_case_ids:
            continue
        round_rows = round_rows_by_case.get(case_id, {})
        if not round_rows:
            continue
        has_recoverable_round = any(
            row.get("error_stage") == "llm_log_parse" and row.get("write_api_response")
            for row in round_rows.values()
        )
        if has_recoverable_round:
            recoverable_prior_results[case_id] = list(round_rows.values())

    retained_rows = list(passthrough_rows)
    for (case_id, _round_index), row in latest_rows_by_case_round.items():
        if case_id in completed_case_ids:
            retained_rows.append(row)
    _rewrite_jsonl_file(results_file, retained_rows)
    return completed_case_ids, recoverable_prior_results


def _rewrite_jsonl_file(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_simulation_error_rows(result_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    error_rows: list[dict[str, Any]] = []
    for row in result_rows:
        if not row.get("error"):
            continue
        error_rows.append(
            {
                "run_key": row.get("run_key"),
                "run_token": row.get("run_token"),
                "case_id": row.get("case_id"),
                "conversation_id": row.get("conversation_id"),
                "round_index": row.get("round_index"),
                "model_name": row.get("model_name"),
                "fact_prompt_name": row.get("fact_prompt_name"),
                "update_prompt_name": row.get("update_prompt_name"),
                "error": row.get("error"),
                "error_stage": row.get("error_stage"),
                "error_detail": row.get("error_detail"),
                "input_text": row.get("input_text"),
                "fact_raw_response": row.get("fact_raw_response"),
                "update_prompt_text": row.get("update_prompt_text"),
                "update_raw_response": row.get("update_raw_response"),
                "messages": row.get("messages"),
                "facts": row.get("facts"),
                "usage": row.get("usage"),
            }
        )
    return error_rows


def run_simulation_case(
    simulation_case: SimulationCase,
    *,
    run_identity: SimulationRunIdentity,
    fact_prompt_spec: PromptSpec,
    update_prompt_spec: PromptSpec,
    model_name: str,
    fact_response_fn: LLMResponseFn,
    update_response_fn: LLMResponseFn,
    embedding_fn: EmbeddingFn,
    top_k: int = 5,
    on_llm_call_success: Callable[[str], None] | None = None,
) -> list[SimulationRoundResult]:
    """执行单个 conversation 的多轮模拟。

    每一轮都会走 fact 提取、旧记忆召回、update 决策和 memory state 应用，
    并把中间输入输出、usage 和错误信息都整理进结果对象里。

    Args:
        simulation_case: 已经按 round 切好的 conversation。
        run_identity: 当前运行的唯一标识和产物路径集合。
        fact_prompt_spec: fact 提取 prompt 规格。
        update_prompt_spec: update 决策 prompt 规格。
        model_name: 结果记录用的模型名。
        fact_response_fn: fact 提取阶段的 LLM 调用函数。
        update_response_fn: update 阶段的 LLM 调用函数。
        embedding_fn: 文本 embedding 函数，用于记忆召回和 action 入库。
        top_k: 每个 fact 召回多少条旧记忆。
        on_llm_call_success: 单次 LLM 调用成功后的回调；fact/update 各成功一次就触发一次。

    Returns:
        list[SimulationRoundResult]: 当前 conversation 每一轮的完整执行结果。
    """
    state = MemoryState()
    results: list[SimulationRoundResult] = []
    embedding_cache: dict[str, list[float]] = {}
    for round_item in simulation_case.rounds:
        started = time.perf_counter()
        memory_before = state.snapshot()
        error: str | None = None
        error_stage: str | None = None
        error_detail: dict[str, Any] | None = None
        facts: list[str] = []
        fact_raw_response = ""
        update_raw_response = ""
        update_prompt_text = ""
        usage: dict[str, Any] | None = None
        actions: list[dict[str, Any]] = []
        retrieved_memories_by_fact: list[dict[str, Any]] = []
        retrieved_old_memories: list[dict[str, Any]] = []
        try:
            error_stage = "fact_request"
            fact_messages = build_prompt_messages(fact_prompt_spec, round_item.input_text)
            parse_fact_with_retry = build_retryable_fact_parser(fact_response_fn=fact_response_fn, fact_messages=fact_messages)
            fact_raw_response, fact_usage, facts = parse_fact_with_retry()
            if on_llm_call_success is not None:
                on_llm_call_success("fact")
            if fact_usage is not None:
                usage = fact_usage

            error_stage = "fact_embedding"
            fact_embeddings = embed_texts_with_cache(facts, embedding_fn=embedding_fn, cache=embedding_cache)
            deduped_old_memories: dict[str, dict[str, Any]] = {}
            for fact_text, fact_embedding in zip(facts, fact_embeddings, strict=False):
                top_memories = retrieve_top_memories(query_embedding=fact_embedding, memories=state.list_active_memories(), top_k=top_k)
                retrieved_memories_by_fact.append({"fact": fact_text, "matches": top_memories})
                for memory in top_memories:
                    deduped_old_memories[memory["id"]] = {"id": memory["id"], "text": memory.get("text", "")}
            retrieved_old_memories = list(deduped_old_memories.values())

            temp_id_mapping: dict[str, str] = {}
            prompt_memories: list[dict[str, Any]] = []
            for index, memory in enumerate(retrieved_old_memories):
                temp_id = str(index)
                temp_id_mapping[temp_id] = str(memory["id"])
                prompt_memories.append({"id": temp_id, "text": memory["text"]})

            error_stage = "update_request"
            update_prompt_text = build_update_memory_prompt(
                retrieved_old_memories=prompt_memories,
                new_facts=facts,
                custom_update_prompt=update_prompt_spec.prompt_text,
            )
            parse_update_with_retry = build_retryable_update_parser(
                update_response_fn=update_response_fn,
                update_messages=[{"role": "user", "content": update_prompt_text}],
            )
            update_raw_response, update_usage, actions = parse_update_with_retry()
            if on_llm_call_success is not None:
                on_llm_call_success("update")
            if usage is None and update_usage is not None:
                usage = update_usage
            resolved_actions = _resolve_action_ids(actions, temp_id_mapping)
            action_texts = sorted(
                {
                    str(item.get("text", "")).strip()
                    for item in resolved_actions
                    if str(item.get("text", "")).strip()
                }
            )
            error_stage = "action_embedding"
            action_embeddings = embed_texts_with_cache(action_texts, embedding_fn=embedding_fn, cache=embedding_cache)
            embeddings_by_text = {text: embedding for text, embedding in zip(action_texts, action_embeddings, strict=False)}
            error_stage = "apply_actions"
            actions = state.apply_actions(resolved_actions, embeddings_by_text=embeddings_by_text, round_index=round_item.round_index)
            error_stage = None
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            error_detail = build_error_detail(exc)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        results.append(
            SimulationRoundResult(
                run_key=run_identity.run_key,
                run_token=run_identity.run_token,
                case_id=simulation_case.case_id,
                conversation_id=simulation_case.conversation_id,
                round_index=round_item.round_index,
                fact_prompt_name=fact_prompt_spec.prompt_name,
                fact_prompt_file=fact_prompt_spec.prompt_file,
                update_prompt_name=update_prompt_spec.prompt_name,
                update_prompt_file=update_prompt_spec.prompt_file,
                model_name=model_name,
                ingest_mode=simulation_case.ingest_mode,
                window_size=simulation_case.window_size,
                bot_prompt=simulation_case.bot_prompt,
                messages=round_item.messages,
                input_text=round_item.input_text,
                facts=facts,
                fact_raw_response=fact_raw_response,
                retrieved_memories_by_fact=retrieved_memories_by_fact,
                retrieved_old_memories=retrieved_old_memories,
                update_prompt_text=update_prompt_text,
                update_raw_response=update_raw_response,
                actions=actions,
                memory_before=memory_before,
                memory_after=state.snapshot(),
                latency_ms=latency_ms,
                usage=usage,
                error=error,
                error_stage=error_stage,
                error_detail=error_detail,
            )
        )
    return results


def _resolve_action_ids(actions: list[dict[str, Any]], temp_id_mapping: dict[str, str]) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for action in actions:
        item = dict(action)
        raw_id = str(item.get("id", "")).strip()
        if raw_id:
            item["id"] = temp_id_mapping.get(raw_id, raw_id)
        resolved.append(item)
    return resolved


def run_simulation_cases_with_response_fns(
    *,
    simulation_cases: list[dict[str, Any]] | list[SimulationCase],
    input_file: Path,
    input_fingerprint: str | None = None,
    fact_prompt_file: Path,
    fact_prompt_spec: PromptSpec,
    update_prompt_file: Path | None,
    update_prompt_spec: PromptSpec,
    model_name: str,
    output_dir: Path,
    fact_response_fn: LLMResponseFn,
    update_response_fn: LLMResponseFn,
    embedding_fn: EmbeddingFn,
    max_workers: int = 4,
    request_config: dict[str, Any] | None = None,
    sample_seed: int | None = None,
    sample_row_limit: int | None = None,
) -> dict[str, Any]:
    """用外部注入的 LLM/embedding 函数执行一批 simulation cases。

    这是 simulator 的核心执行器。上层无论是 debug、本地 vLLM，还是各类
    OpenAI 兼容网关，最终都会落到这里统一做并发、断点续跑、结果落盘和
    summary 汇总。

    Args:
        simulation_cases: 已准备好的 simulation cases。
        input_file: 本次运行对应的原始输入文件。
        input_fingerprint: 输入指纹；抽样运行时由上游基于已选 case 生成，避免整文件哈希。
        fact_prompt_file: fact prompt 文件路径。
        fact_prompt_spec: fact prompt 规格对象。
        update_prompt_file: update prompt 文件路径。
        update_prompt_spec: update prompt 规格对象。
        model_name: 结果记录用的模型名。
        output_dir: 输出目录。
        fact_response_fn: fact 提取阶段的 LLM 调用函数。
        update_response_fn: update 决策阶段的 LLM 调用函数。
        embedding_fn: embedding 调用函数。
        max_workers: conversation 级别并发数。
        request_config: 本次请求使用的采样参数；会写入 summary。
        sample_seed: 上游抽样时使用的随机种子。
        sample_row_limit: 抽样时允许读取的原始记录上限。

    Returns:
        dict[str, Any]: 本次运行的 summary 摘要，包括结果文件和统计计数。
    """
    run_identity = build_simulation_run_identity(
        input_file=input_file,
        input_fingerprint=input_fingerprint,
        fact_prompt_spec=fact_prompt_spec,
        update_prompt_spec=update_prompt_spec,
        fact_prompt_file=fact_prompt_file,
        update_prompt_file=update_prompt_file,
        model_name=model_name,
        output_dir=output_dir,
        request_config=request_config,
    )
    run_identity.results_file.parent.mkdir(parents=True, exist_ok=True)
    run_identity.summary_file.parent.mkdir(parents=True, exist_ok=True)
    normalized_cases = [case if isinstance(case, SimulationCase) else SimulationCase.model_validate(case) for case in simulation_cases]
    expected_round_count_by_case = {case.case_id: len(case.rounds) for case in normalized_cases}
    completed_case_ids, _ = _prepare_simulation_results_for_resume(run_identity.results_file, expected_round_count_by_case)
    pending_cases = [case for case in normalized_cases if case.case_id not in completed_case_ids]
    total_case_count = len(normalized_cases)
    skipped_count = total_case_count - len(pending_cases)
    written_round_count = 0
    error_count = 0
    max_workers = max(1, min(max_workers, len(pending_cases) or 1))
    total_llm_call_count = sum(len(case.rounds) * 2 for case in normalized_cases)
    skipped_llm_call_count = sum(len(case.rounds) * 2 for case in normalized_cases if case.case_id in completed_case_ids)
    progress_desc = f"{fact_prompt_spec.prompt_name} | {update_prompt_spec.prompt_name} | {model_name}"
    progress = tqdm(
        total=total_llm_call_count,
        desc=progress_desc,
        unit="llm_call",
        initial=skipped_llm_call_count,
        leave=True,
    )

    def on_llm_call_success(_stage: str) -> None:
        progress.update(1)

    try:
        if max_workers == 1:
            for case in pending_cases:
                for result in run_simulation_case(
                    case,
                    run_identity=run_identity,
                    fact_prompt_spec=fact_prompt_spec,
                    update_prompt_spec=update_prompt_spec,
                    model_name=model_name,
                    fact_response_fn=fact_response_fn,
                    update_response_fn=update_response_fn,
                    embedding_fn=embedding_fn,
                    on_llm_call_success=on_llm_call_success,
                ):
                    append_jsonl(run_identity.results_file, result.model_dump(mode="json"))
                    written_round_count += 1
                    if result.error:
                        error_count += 1
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {
                    executor.submit(
                        run_simulation_case,
                        case,
                        run_identity=run_identity,
                        fact_prompt_spec=fact_prompt_spec,
                        update_prompt_spec=update_prompt_spec,
                        model_name=model_name,
                        fact_response_fn=fact_response_fn,
                        update_response_fn=update_response_fn,
                        embedding_fn=embedding_fn,
                        on_llm_call_success=on_llm_call_success,
                    ): case.case_id
                    for case in pending_cases
                }
                for future in as_completed(future_map):
                    results = future.result()
                    for result in results:
                        append_jsonl(run_identity.results_file, result.model_dump(mode="json"))
                        written_round_count += 1
                        if result.error:
                            error_count += 1
    finally:
        progress.close()

    result_rows = load_jsonl_rows(run_identity.results_file)
    result_count = len(result_rows)
    _rewrite_jsonl_file(run_identity.errors_file, build_simulation_error_rows(result_rows))
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_key": run_identity.run_key,
        "run_token": run_identity.run_token,
        "input_file": input_file.as_posix(),
        "data_source": infer_data_source_from_input_file(input_file),
        "input_fingerprint": run_identity.input_fingerprint,
        "fact_prompt_md5": run_identity.fact_prompt_md5,
        "update_prompt_md5": run_identity.update_prompt_md5,
        "request_config_token": run_identity.request_config_token,
        "fact_prompt_name": fact_prompt_spec.prompt_name,
        "fact_prompt_file": fact_prompt_spec.prompt_file,
        "update_prompt_name": update_prompt_spec.prompt_name,
        "update_prompt_file": update_prompt_spec.prompt_file,
        "model_name": model_name,
        "request_config": request_config or {},
        "sample_seed": sample_seed,
        "sample_row_limit": sample_row_limit,
        "ingest_mode": normalized_cases[0].ingest_mode if normalized_cases else "window_10",
        "window_size": normalized_cases[0].window_size if normalized_cases else 10,
        "results_file": run_identity.results_file.as_posix(),
        "errors_file": run_identity.errors_file.as_posix(),
        "result_count": result_count,
        "total_case_count": total_case_count,
        "scheduled_count": len(pending_cases),
        "written_round_count": written_round_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
        "total_llm_call_count": total_llm_call_count,
        "skipped_llm_call_count": skipped_llm_call_count,
    }
    write_json(run_identity.summary_file, summary)
    return {
        "run_key": run_identity.run_key,
        "run_token": run_identity.run_token,
        "input_file": input_file.as_posix(),
        "data_source": infer_data_source_from_input_file(input_file),
        "results_file": run_identity.results_file.as_posix(),
        "errors_file": run_identity.errors_file.as_posix(),
        "summary_file": run_identity.summary_file.as_posix(),
        "result_count": result_count,
        "total_case_count": total_case_count,
        "scheduled_count": len(pending_cases),
        "written_round_count": written_round_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
        "total_llm_call_count": total_llm_call_count,
        "skipped_llm_call_count": skipped_llm_call_count,
    }


def run_openai_simulation_cases(
    *,
    simulation_cases: list[dict[str, Any]] | list[SimulationCase],
    input_file: Path,
    input_fingerprint: str | None = None,
    fact_prompt_file: Path,
    fact_prompt_spec: PromptSpec,
    update_prompt_file: Path | None,
    update_prompt_spec: PromptSpec,
    model_name: str,
    result_model_name: str | None = None,
    output_dir: Path,
    max_workers: int = 4,
    openai_base_url: str | None = None,
    openai_api_key_override: str | None = None,
    allow_chat_template_kwargs: bool = False,
    allow_extra_body_enable_thinking: bool = False,
    enable_think: bool | None = None,
    sample_seed: int | None = None,
    sample_row_limit: int | None = None,
) -> dict[str, Any]:
    """用 OpenAI 兼容接口执行一批 simulation cases。

    这个函数负责把统一的 simulator 执行链接到具体的 OpenAI 兼容 provider，
    包括本地 vLLM、百炼兼容接口和其它兼容网关。

    Args:
        simulation_cases: 已准备好的 simulation cases。
        input_file: 本次运行对应的原始输入文件。
        input_fingerprint: 输入指纹；抽样运行时由上游基于已选 case 生成。
        fact_prompt_file: fact prompt 文件路径。
        fact_prompt_spec: fact prompt 规格对象。
        update_prompt_file: update prompt 文件路径。
        update_prompt_spec: update prompt 规格对象。
        model_name: 实际请求 provider 时使用的模型名。
        result_model_name: 结果落盘时使用的模型名；为空时沿用 model_name。
        output_dir: 输出目录。
        max_workers: conversation 级别并发数。
        openai_base_url: OpenAI 兼容接口 base URL。
        openai_api_key_override: 显式覆盖的 API Key。
        allow_chat_template_kwargs: 是否允许透传 vLLM 的 chat_template_kwargs。
        allow_extra_body_enable_thinking: 是否允许透传 extra_body.enable_thinking。
        enable_think: reasoning 开关值。
        sample_seed: 上游抽样时使用的随机种子。
        sample_row_limit: 抽样时允许读取的原始记录上限。

    Returns:
        dict[str, Any]: 统一格式的运行摘要。
    """
    effective_result_model_name = result_model_name or model_name
    request_config = build_memory_simulator_request_config(
        allow_chat_template_kwargs=allow_chat_template_kwargs,
        allow_extra_body_enable_thinking=allow_extra_body_enable_thinking,
        enable_think=enable_think,
    )
    response_fn = build_openai_response_fn(
        model_name,
        base_url_override=openai_base_url,
        api_key_override=openai_api_key_override,
        extra_request_params=request_config,
    )
    embedding_fn = build_dashscope_embedding_fn()
    return run_simulation_cases_with_response_fns(
        simulation_cases=simulation_cases,
        input_file=input_file,
        input_fingerprint=input_fingerprint,
        fact_prompt_file=fact_prompt_file,
        fact_prompt_spec=fact_prompt_spec,
        update_prompt_file=update_prompt_file,
        update_prompt_spec=update_prompt_spec,
        model_name=effective_result_model_name,
        output_dir=output_dir,
        fact_response_fn=response_fn,
        update_response_fn=response_fn,
        embedding_fn=embedding_fn,
        max_workers=max_workers,
        request_config=request_config,
        sample_seed=sample_seed,
        sample_row_limit=sample_row_limit,
    )


def load_jsonl_rows_lenient(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def extract_llm_log_response_text(row: dict[str, Any]) -> str:
    response = row.get("response")
    if not isinstance(response, dict):
        return ""
    parsed = response.get("parsed")
    if isinstance(parsed, str) and parsed.strip():
        return parsed
    content = response.get("content")
    if isinstance(content, str) and content.strip():
        return content
    return ""


def extract_llm_log_usage(row: dict[str, Any]) -> dict[str, Any] | None:
    response = row.get("response")
    if not isinstance(response, dict):
        return None
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return None
    return dict(usage)


def merge_usage_dicts(*usage_rows: dict[str, Any] | None) -> dict[str, Any] | None:
    merged: dict[str, Any] = {}
    has_usage = False
    for usage in usage_rows:
        if not isinstance(usage, dict):
            continue
        has_usage = True
        for key, value in usage.items():
            if isinstance(value, (int, float)):
                merged[key] = merged.get(key, 0) + value
            elif key not in merged:
                merged[key] = value
    if not has_usage:
        return None
    return merged


def build_memory_api_request_payload(
    simulation_case: SimulationCase,
    *,
    run_identity: SimulationRunIdentity,
    round_index: int,
    messages: list[dict[str, Any]],
    fact_prompt_text: str,
    update_prompt_text: str,
) -> dict[str, Any]:
    user_id = simulation_case.user_id or simulation_case.conversation_id
    assistant_id = simulation_case.bot_id or simulation_case.conversation_id
    group_id = run_identity.run_token
    case_id = simulation_case.case_id or simulation_case.conversation_id
    return {
        "log_id": f"{group_id}_{case_id}_r{round_index}",
        "user_id": user_id,
        "assistant_id": assistant_id,
        "group_id": group_id,
        "product": "memory_simulator_v2",
        "user_name": simulation_case.user_name,
        "bot_name": simulation_case.assistant_name,
        "bot_prompt": simulation_case.bot_prompt,
        "fact_prompt": fact_prompt_text,
        "update_prompt": update_prompt_text,
        "msgs": [
            {
                "role": str(item.get("role", "")).strip(),
                "text": str(item.get("content", "")).strip(),
                "ts_ms": item.get("ts_ms") or 0,
            }
            for item in messages
            if str(item.get("role", "")).strip() and str(item.get("content", "")).strip()
        ],
    }


def post_memory_write(
    *,
    memory_api_base_url: str,
    payload: dict[str, Any],
    timeout_sec: int = DEFAULT_MEMORY_API_TIMEOUT_SEC,
) -> dict[str, Any]:
    response = requests.post(
        f"{memory_api_base_url.rstrip('/')}/memory/write",
        json=payload,
        timeout=timeout_sec,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError("memory/write 返回格式不合法。")
    return data


def read_memory_anchor_state(
    *,
    history_db_path: Path | None,
    user_id: str,
    assistant_id: str,
    group_id: str,
) -> dict[str, Any] | None:
    """从 history sqlite 中读取当前 session 的 memory anchor。"""
    if history_db_path is None:
        return None
    if not history_db_path.exists():
        raise click.ClickException(f"history_db_path 不存在: {history_db_path}")
    with sqlite3.connect(history_db_path) as connection:
        row = connection.execute(
            """
            SELECT user_id, agent_id, run_id, anchor_content, word_count, created_at, updated_at
            FROM memory_anchor_state
            WHERE user_id = ? AND agent_id = ? AND run_id = ?
            """,
            (user_id, assistant_id, group_id),
        ).fetchone()
    if row is None:
        return None
    return {
        "user_id": row[0],
        "assistant_id": row[1],
        "group_id": row[2],
        "anchor_content": row[3],
        "word_count": int(row[4] or 0),
        "created_at": row[5],
        "updated_at": row[6],
    }


def find_llm_log_row_by_request_identity(
    rows: list[dict[str, Any]],
    *,
    user_id: str,
    agent_id: str,
    run_id: str,
    stage: str,
) -> dict[str, Any] | None:
    normalized_stage = stage.strip().lower()
    for row in reversed(rows):
        if str(row.get("user_id", "")).strip() != user_id:
            continue
        if str(row.get("agent_id", "")).strip() != agent_id:
            continue
        if str(row.get("run_id", "")).strip() != run_id:
            continue
        context = row.get("context")
        if not isinstance(context, dict):
            continue
        row_stage = str(context.get("stage", "")).strip().lower()
        if row_stage == normalized_stage:
            return row
    return None


def wait_for_memory_api_llm_logs(
    *,
    llm_log_file: Path,
    start_row_count: int,
    user_id: str,
    agent_id: str,
    run_id: str,
    timeout_sec: float = DEFAULT_LLM_LOG_POLL_TIMEOUT_SEC,
    poll_interval_sec: float = DEFAULT_LLM_LOG_POLL_INTERVAL_SEC,
) -> tuple[dict[str, Any], dict[str, Any]]:
    deadline = time.time() + timeout_sec
    last_fact_row: dict[str, Any] | None = None
    last_update_row: dict[str, Any] | None = None
    while time.time() <= deadline:
        rows = load_jsonl_rows_lenient(llm_log_file)
        candidate_rows = rows[start_row_count:]
        if last_fact_row is None:
            last_fact_row = find_llm_log_row_by_request_identity(
                candidate_rows,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                stage="fact_extraction",
            )
        if last_update_row is None:
            last_update_row = find_llm_log_row_by_request_identity(
                candidate_rows,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                stage="memory_update",
            )
        if last_fact_row is not None and last_update_row is not None:
            return last_fact_row, last_update_row
        # fact 提取为空时 server 跳过 update 阶段，不会有 memory_update 日志
        if last_fact_row is not None and not extract_llm_log_response_text(last_fact_row).strip():
            return last_fact_row, {}
        time.sleep(poll_interval_sec)
    missing: list[str] = []
    if last_fact_row is None:
        missing.append("fact")
    if last_update_row is None:
        missing.append("update")
    raise RuntimeError(f"等待 llm_logs 超时，缺少阶段: {', '.join(missing)}")


def parse_retrieved_old_memories_from_update_prompt(update_prompt_text: str) -> list[dict[str, Any]]:
    stripped = update_prompt_text.strip()
    if not stripped or "Current memory is empty." in stripped:
        return []
    old_memory_block = _extract_fenced_block_after_anchor(stripped, "Below is the current content of my memory")
    if not old_memory_block:
        return []
    parsed = _parse_python_or_json_list(old_memory_block)
    if not isinstance(parsed, list):
        return []
    return [dict(item) for item in parsed if isinstance(item, dict)]


def resolve_prompt_memory_mapping(
    prompt_memories: list[dict[str, Any]],
    memory_before: list[dict[str, Any]],
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    available_memories = [dict(item) for item in memory_before if isinstance(item, dict)]
    used_ids: set[str] = set()
    temp_id_mapping: dict[str, str] = {}
    resolved_memories: list[dict[str, Any]] = []
    for prompt_memory in prompt_memories:
        temp_id = str(prompt_memory.get("id", "")).strip()
        memory_text = str(prompt_memory.get("text", "")).strip()
        matched_memory: dict[str, Any] | None = None
        for memory in available_memories:
            memory_id = str(memory.get("id", "")).strip()
            if not memory_id or memory_id in used_ids:
                continue
            if str(memory.get("text", "")).strip() != memory_text:
                continue
            matched_memory = memory
            break
        if matched_memory is not None:
            actual_id = str(matched_memory.get("id", "")).strip()
            temp_id_mapping[temp_id] = actual_id
            used_ids.add(actual_id)
            resolved_memories.append({"id": actual_id, "text": memory_text})
        else:
            resolved_memories.append({"id": temp_id, "text": memory_text})
    return temp_id_mapping, resolved_memories


def resolve_actions_with_local_ids(
    actions: list[dict[str, Any]],
    *,
    temp_id_mapping: dict[str, str],
    write_api_response: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    candidate_memory_ids_by_text: dict[str, list[str]] = {}
    if isinstance(write_api_response, dict):
        for item in write_api_response.get("new_memories", []) or []:
            if not isinstance(item, dict):
                continue
            memory_id = str(item.get("memory_id", "")).strip()
            content = str(item.get("content", "")).strip()
            if not memory_id or not content:
                continue
            candidate_memory_ids_by_text.setdefault(content, []).append(memory_id)

    resolved: list[dict[str, Any]] = []
    for action in actions:
        item = dict(action)
        raw_id = str(item.get("id", "")).strip()
        event = str(item.get("event", "")).strip().upper()
        text = str(item.get("text", "")).strip()
        if text and candidate_memory_ids_by_text.get(text):
            item["id"] = candidate_memory_ids_by_text[text].pop(0)
        elif raw_id and raw_id in temp_id_mapping:
            item["id"] = temp_id_mapping[raw_id]
        elif raw_id:
            item["id"] = raw_id
        if event:
            item["event"] = event
        resolved.append(item)
    return resolved


def run_memory_api_simulation_case(
    simulation_case: SimulationCase,
    *,
    run_identity: SimulationRunIdentity,
    fact_prompt_spec: PromptSpec,
    update_prompt_spec: PromptSpec,
    model_name: str,
    memory_api_base_url: str,
    llm_log_file: Path,
    on_round_complete: Callable[[], None] | None = None,
    prior_round_results: dict[int, dict[str, Any]] | None = None,
    history_db_path: Path | None = None,
) -> list[SimulationRoundResult]:
    state = MemoryState()
    results: list[SimulationRoundResult] = []
    for round_item in simulation_case.rounds:
        prior = (prior_round_results or {}).get(round_item.round_index)

        # 路径 1: 上次成功的 round → 直接复用结果
        if prior and not prior.get("error"):
            state.restore_from_snapshot(prior.get("memory_after") or [])
            results.append(SimulationRoundResult.model_validate(prior))
            if on_round_complete is not None:
                on_round_complete()
            continue

        started = time.perf_counter()
        memory_before = state.snapshot()
        error: str | None = None
        error_stage: str | None = None
        error_detail: dict[str, Any] | None = None
        fact_raw_response = ""
        update_raw_response = ""
        update_prompt_text = ""
        usage: dict[str, Any] | None = None
        facts: list[str] = []
        actions: list[dict[str, Any]] = []
        resolved_actions: list[dict[str, Any]] = []
        retrieved_memories_by_fact: list[dict[str, Any]] = []
        retrieved_old_memories: list[dict[str, Any]] = []
        write_api_response: dict[str, Any] | None = None
        anchor_after: dict[str, Any] | None = None
        try:
            request_payload = build_memory_api_request_payload(
                simulation_case,
                run_identity=run_identity,
                round_index=round_item.round_index,
                messages=round_item.messages,
                fact_prompt_text=fact_prompt_spec.prompt_text,
                update_prompt_text=update_prompt_spec.prompt_text,
            )

            # 路径 2: llm_log 超时但 API 成功 → 跳过 API 调用，从全量 llm_log 搜索
            if prior and prior.get("error_stage") == "llm_log_parse" and prior.get("write_api_response"):
                write_api_response = prior["write_api_response"]
                llm_log_start_row_count = 0  # 搜索整个文件
            else:
                # 路径 3: 正常流程
                llm_log_start_row_count = len(load_jsonl_rows_lenient(llm_log_file))
                error_stage = "memory_write"
                write_api_response = post_memory_write(memory_api_base_url=memory_api_base_url, payload=request_payload)

            anchor_after = read_memory_anchor_state(
                history_db_path=history_db_path,
                user_id=str(request_payload.get("user_id", "")).strip(),
                assistant_id=str(request_payload.get("assistant_id", "")).strip(),
                group_id=str(request_payload.get("group_id", "")).strip(),
            )

            error_stage = "llm_log_parse"
            fact_log_row, update_log_row = wait_for_memory_api_llm_logs(
                llm_log_file=llm_log_file,
                start_row_count=llm_log_start_row_count,
                user_id=str(request_payload.get("user_id", "")).strip(),
                agent_id=str(request_payload.get("assistant_id", "")).strip(),
                run_id=str(request_payload.get("group_id", "")).strip(),
            )
            fact_raw_response = extract_llm_log_response_text(fact_log_row)
            update_raw_response = extract_llm_log_response_text(update_log_row)
            usage = merge_usage_dicts(extract_llm_log_usage(fact_log_row), extract_llm_log_usage(update_log_row))
            facts = parse_facts_response(fact_raw_response)
            actions = parse_update_response(update_raw_response)
            update_request = update_log_row.get("request") if isinstance(update_log_row.get("request"), dict) else {}
            update_messages = update_request.get("messages") if isinstance(update_request, dict) else []
            if isinstance(update_messages, list) and update_messages:
                update_prompt_text = str(update_messages[0].get("content", "")).strip()
            prompt_memories = parse_retrieved_old_memories_from_update_prompt(update_prompt_text)
            temp_id_mapping, retrieved_old_memories = resolve_prompt_memory_mapping(prompt_memories, memory_before)
            resolved_actions = resolve_actions_with_local_ids(
                actions,
                temp_id_mapping=temp_id_mapping,
                write_api_response=write_api_response,
            )
            error_stage = "apply_actions"
            actions = state.apply_actions(
                resolved_actions,
                embeddings_by_text={},
                round_index=round_item.round_index,
            )
            error_stage = None
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            error_detail = build_error_detail(exc)
        finally:
            if on_round_complete is not None:
                on_round_complete()

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        results.append(
            SimulationRoundResult(
                run_key=run_identity.run_key,
                run_token=run_identity.run_token,
                case_id=simulation_case.case_id,
                conversation_id=simulation_case.conversation_id,
                round_index=round_item.round_index,
                fact_prompt_name=fact_prompt_spec.prompt_name,
                fact_prompt_file=fact_prompt_spec.prompt_file,
                update_prompt_name=update_prompt_spec.prompt_name,
                update_prompt_file=update_prompt_spec.prompt_file,
                model_name=model_name,
                ingest_mode=simulation_case.ingest_mode,
                window_size=simulation_case.window_size,
                bot_prompt=simulation_case.bot_prompt,
                messages=round_item.messages,
                input_text=round_item.input_text,
                facts=facts,
                fact_raw_response=fact_raw_response,
                retrieved_memories_by_fact=retrieved_memories_by_fact,
                retrieved_old_memories=retrieved_old_memories,
                update_prompt_text=update_prompt_text,
                update_raw_response=update_raw_response,
                actions=actions,
                memory_before=memory_before,
                memory_after=state.snapshot(),
                anchor_after=anchor_after,
                write_api_response=write_api_response,
                latency_ms=latency_ms,
                usage=usage,
                error=error,
                error_stage=error_stage,
                error_detail=error_detail,
            )
        )
    return results


def run_memory_api_simulation_cases(
    *,
    simulation_cases: list[dict[str, Any]] | list[SimulationCase],
    input_file: Path,
    input_fingerprint: str | None = None,
    fact_prompt_file: Path,
    fact_prompt_spec: PromptSpec,
    update_prompt_file: Path | None,
    update_prompt_spec: PromptSpec,
    model_name: str,
    output_dir: Path,
    memory_api_base_url: str,
    llm_log_file: Path,
    max_workers: int = 4,
    sample_seed: int | None = None,
    sample_row_limit: int | None = None,
    history_db_path: Path | None = None,
) -> dict[str, Any]:
    request_config = {
        "mode": "memory_api_v2",
        "memory_api_base_url": memory_api_base_url,
        "llm_log_file": llm_log_file.as_posix(),
    }
    run_identity = build_simulation_run_identity(
        input_file=input_file,
        input_fingerprint=input_fingerprint,
        fact_prompt_spec=fact_prompt_spec,
        update_prompt_spec=update_prompt_spec,
        fact_prompt_file=fact_prompt_file,
        update_prompt_file=update_prompt_file,
        model_name=model_name,
        output_dir=output_dir,
        request_config=request_config,
    )
    run_identity.results_file.parent.mkdir(parents=True, exist_ok=True)
    run_identity.summary_file.parent.mkdir(parents=True, exist_ok=True)
    normalized_cases = [case if isinstance(case, SimulationCase) else SimulationCase.model_validate(case) for case in simulation_cases]
    expected_round_count_by_case = {case.case_id: len(case.rounds) for case in normalized_cases}
    completed_case_ids, recoverable_prior_results = _prepare_simulation_results_for_resume(run_identity.results_file, expected_round_count_by_case)
    pending_cases = [case for case in normalized_cases if case.case_id not in completed_case_ids]
    total_case_count = len(normalized_cases)
    skipped_count = total_case_count - len(pending_cases)
    written_round_count = 0
    error_count = 0
    total_llm_call_count = sum(len(case.rounds) * 2 for case in normalized_cases)
    skipped_llm_call_count = sum(len(case.rounds) * 2 for case in normalized_cases if case.case_id in completed_case_ids)
    progress_desc = f"{fact_prompt_spec.prompt_name} | {update_prompt_spec.prompt_name} | {model_name}"
    progress = tqdm(
        total=total_llm_call_count,
        desc=progress_desc,
        unit="llm_call",
        initial=skipped_llm_call_count,
        leave=True,
    )

    def on_round_complete() -> None:
        progress.update(2)

    max_workers = max(1, min(max_workers, len(pending_cases) or 1))
    try:
        if max_workers == 1:
            for case in pending_cases:
                prior_rows = recoverable_prior_results.get(case.case_id)
                prior_round_results = {int(r["round_index"]): r for r in prior_rows} if prior_rows else None
                for result in run_memory_api_simulation_case(
                    case,
                    run_identity=run_identity,
                    fact_prompt_spec=fact_prompt_spec,
                    update_prompt_spec=update_prompt_spec,
                    model_name=model_name,
                    memory_api_base_url=memory_api_base_url,
                    llm_log_file=llm_log_file,
                    on_round_complete=on_round_complete,
                    prior_round_results=prior_round_results,
                    history_db_path=history_db_path,
                ):
                    append_jsonl(run_identity.results_file, result.model_dump(mode="json"))
                    written_round_count += 1
                    if result.error:
                        error_count += 1
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {
                    executor.submit(
                        run_memory_api_simulation_case,
                        case,
                        run_identity=run_identity,
                        fact_prompt_spec=fact_prompt_spec,
                        update_prompt_spec=update_prompt_spec,
                        model_name=model_name,
                        memory_api_base_url=memory_api_base_url,
                        llm_log_file=llm_log_file,
                        on_round_complete=on_round_complete,
                        prior_round_results=(
                            {int(r["round_index"]): r for r in recoverable_prior_results[case.case_id]}
                            if case.case_id in recoverable_prior_results
                            else None
                        ),
                        history_db_path=history_db_path,
                    ): case.case_id
                    for case in pending_cases
                }
                for future in as_completed(future_map):
                    results = future.result()
                    for result in results:
                        append_jsonl(run_identity.results_file, result.model_dump(mode="json"))
                        written_round_count += 1
                        if result.error:
                            error_count += 1
    finally:
        progress.close()

    result_rows = load_jsonl_rows(run_identity.results_file)
    result_count = len(result_rows)
    _rewrite_jsonl_file(run_identity.errors_file, build_simulation_error_rows(result_rows))
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_key": run_identity.run_key,
        "run_token": run_identity.run_token,
        "input_file": input_file.as_posix(),
        "data_source": infer_data_source_from_input_file(input_file),
        "input_fingerprint": run_identity.input_fingerprint,
        "fact_prompt_md5": run_identity.fact_prompt_md5,
        "update_prompt_md5": run_identity.update_prompt_md5,
        "request_config_token": run_identity.request_config_token,
        "fact_prompt_name": fact_prompt_spec.prompt_name,
        "fact_prompt_file": fact_prompt_spec.prompt_file,
        "update_prompt_name": update_prompt_spec.prompt_name,
        "update_prompt_file": update_prompt_spec.prompt_file,
        "model_name": model_name,
        "request_config": request_config,
        "sample_seed": sample_seed,
        "sample_row_limit": sample_row_limit,
        "ingest_mode": normalized_cases[0].ingest_mode if normalized_cases else "window_10",
        "window_size": normalized_cases[0].window_size if normalized_cases else 10,
        "results_file": run_identity.results_file.as_posix(),
        "errors_file": run_identity.errors_file.as_posix(),
        "result_count": result_count,
        "total_case_count": total_case_count,
        "scheduled_count": len(pending_cases),
        "written_round_count": written_round_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
        "total_llm_call_count": total_llm_call_count,
        "skipped_llm_call_count": skipped_llm_call_count,
    }
    write_json(run_identity.summary_file, summary)
    return {
        "run_key": run_identity.run_key,
        "run_token": run_identity.run_token,
        "input_file": input_file.as_posix(),
        "data_source": infer_data_source_from_input_file(input_file),
        "results_file": run_identity.results_file.as_posix(),
        "errors_file": run_identity.errors_file.as_posix(),
        "summary_file": run_identity.summary_file.as_posix(),
        "result_count": result_count,
        "total_case_count": total_case_count,
        "scheduled_count": len(pending_cases),
        "written_round_count": written_round_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
        "total_llm_call_count": total_llm_call_count,
        "skipped_llm_call_count": skipped_llm_call_count,
    }
