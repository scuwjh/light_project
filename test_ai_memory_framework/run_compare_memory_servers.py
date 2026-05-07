from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import random
import sqlite3
from threading import Lock
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import click
import requests
from tqdm import tqdm

from run_memory_simulator import DEFAULT_INPUT_FILE, build_simulation_cases_from_raw_file, looks_like_http_url
from src.experiment_protocol.io import write_json
from src.fact_prompt_lab.runner import load_prompt_spec, safe_slug
from src.memory_simulator.runner import (
    DEFAULT_LLM_LOG_POLL_INTERVAL_SEC,
    DEFAULT_LLM_LOG_POLL_TIMEOUT_SEC,
    extract_llm_log_response_text,
    extract_llm_log_usage,
    find_llm_log_row_by_request_identity,
    load_jsonl_rows_lenient,
    merge_usage_dicts,
    parse_facts_response,
    parse_retrieved_old_memories_from_update_prompt,
    parse_update_response,
    resolve_actions_with_local_ids,
    resolve_prompt_memory_mapping,
)
from src.memory_simulator.schema import SimulationCase
from src.shared_env import load_root_env


DEFAULT_OUTPUT_DIR = Path("outputs/debug")
DEFAULT_PRODUCT = "memory_compare"
DEFAULT_MAX_ROUNDS = 5
DEFAULT_WINDOW_SIZE = 20
DEFAULT_RAW_LIST_TOP_K = 200
DEFAULT_LEFT_LABEL = "anchor_off"
DEFAULT_RIGHT_LABEL = "anchor_on"
DEFAULT_SAMPLE_SCOPE_MULTIPLIER = 20
DEFAULT_MAX_WORKERS = 4
DEFAULT_COMPARE_MEMORY_API_TIMEOUT_SEC = 300


load_root_env()


def build_compare_token(
    *,
    conversation_id: str,
    left_label: str,
    right_label: str,
    window_size: int,
    max_rounds: int,
) -> str:
    """生成本次双 server 对比运行的稳定标识。

    参数：
        conversation_id: 被调试的会话 ID。
        left_label: 左侧 server 标签。
        right_label: 右侧 server 标签。
        window_size: 每轮切片大小。
        max_rounds: 最多回放轮数。

    返回值：
        str: 适合写入 group_id 和输出文件名的短标识。
    """
    fingerprint = hashlib.md5(
        f"{conversation_id}|{left_label}|{right_label}|{window_size}|{max_rounds}|{datetime.now(timezone.utc).isoformat()}".encode(
            "utf-8"
        )
    ).hexdigest()[:10]
    return (
        f"compare__{safe_slug(conversation_id, 'conversation')}__"
        f"{safe_slug(left_label, 'left')}__{safe_slug(right_label, 'right')}__{fingerprint}"
    )


def build_batch_token(
    *,
    left_label: str,
    right_label: str,
    max_size: int,
    seed: int | None,
    window_size: int,
    max_rounds: int,
) -> str:
    """生成批量采样任务的 summary 文件标识。"""
    fingerprint = hashlib.md5(
        f"{left_label}|{right_label}|{max_size}|{seed}|{window_size}|{max_rounds}|{datetime.now(timezone.utc).isoformat()}".encode(
            "utf-8"
        )
    ).hexdigest()[:10]
    return (
        f"compare_batch__{safe_slug(left_label, 'left')}__{safe_slug(right_label, 'right')}__"
        f"n_{max_size}__seed_{seed if seed is not None else 'none'}__{fingerprint}"
    )


def resolve_single_simulation_case(
    *,
    input_file: Path,
    conversation_id: str,
    max_rounds: int,
    window_size: int,
    use_filp_prefix: bool,
) -> SimulationCase:
    """从原始数据中解析单个 conversation 的模拟切片结果。

    参数：
        input_file: 原始对话数据文件。
        conversation_id: 目标会话 ID。
        max_rounds: 最多保留多少轮。
        window_size: 每轮消息窗口大小。
        use_filp_prefix: chaiting 数据是否沿用 user/bot 名称前缀。

    返回值：
        SimulationCase: 单个会话的切片结果。
    """
    simulation_cases = build_simulation_cases_from_raw_file(
        input_file,
        max_cases=None,
        max_rounds=max_rounds,
        window_size=window_size,
        use_filp_prefix=use_filp_prefix,
        seed=None,
    )
    matched_cases = [case for case in simulation_cases if case.conversation_id == conversation_id]
    if not matched_cases:
        raise click.ClickException(f"未找到 conversation_id={conversation_id}。")
    if len(matched_cases) > 1:
        raise click.ClickException(f"conversation_id={conversation_id} 命中了多条 case，当前脚本要求唯一命中。")
    return matched_cases[0]


def resolve_sampled_simulation_cases(
    *,
    input_file: Path,
    max_size: int,
    max_rounds: int,
    window_size: int,
    use_filp_prefix: bool,
    seed: int | None,
) -> list[SimulationCase]:
    """按现有 simulator 习惯随机抽样一批 conversation。

    参数：
        input_file: 原始对话数据文件。
        max_size: 目标抽样数量。
        max_rounds: 最多保留多少轮。
        window_size: 每轮消息窗口大小。
        use_filp_prefix: chaiting 数据是否沿用 user/bot 名称前缀。
        seed: 抽样随机种子。

    返回值：
        list[SimulationCase]: 抽中的会话列表。
    """
    if max_size <= 0:
        raise click.ClickException("--max-size 必须大于 0。")
    sample_scope_limit = max_size * DEFAULT_SAMPLE_SCOPE_MULTIPLIER
    candidate_cases = build_simulation_cases_from_raw_file(
        input_file,
        max_cases=sample_scope_limit,
        max_rounds=max_rounds,
        window_size=window_size,
        use_filp_prefix=use_filp_prefix,
        seed=None,
    )
    if not candidate_cases:
        raise click.ClickException("input_file 中没有可用的 simulation cases。")
    if len(candidate_cases) <= max_size:
        return candidate_cases
    sampled_indexes = sorted(random.Random(seed).sample(range(len(candidate_cases)), k=max_size))
    return [candidate_cases[index] for index in sampled_indexes]


def read_prompt_text(prompt_file: Path | None) -> str | None:
    """读取 prompt 文件文本；为空时返回 None。

    参数：
        prompt_file: prompt 文件路径。

    返回值：
        str | None: 归一化后的 prompt 文本。
    """
    if prompt_file is None:
        return None
    prompt_spec = load_prompt_spec(prompt_file)
    return prompt_spec.prompt_text


def build_write_payload(
    *,
    simulation_case: SimulationCase,
    round_index: int,
    messages: list[dict[str, Any]],
    group_id: str,
    fact_prompt_text: str | None,
    update_prompt_text: str | None,
) -> dict[str, Any]:
    """构造 memory/write 请求体。

    参数：
        simulation_case: 当前会话切片信息。
        round_index: 当前轮次。
        messages: 当前轮发送给 server 的消息列表。
        group_id: 本次对比运行的隔离 group_id。
        fact_prompt_text: 可选 fact prompt 覆盖文本。
        update_prompt_text: 可选 update prompt 覆盖文本。

    返回值：
        dict[str, Any]: 可直接发送给 `/memory/write` 的 JSON。
    """
    user_id = simulation_case.user_id or simulation_case.conversation_id
    assistant_id = simulation_case.bot_id or simulation_case.conversation_id
    payload = {
        "log_id": f"{group_id}_r{round_index}",
        "user_id": user_id,
        "assistant_id": assistant_id,
        "group_id": group_id,
        "product": DEFAULT_PRODUCT,
        "user_name": simulation_case.user_name,
        "bot_name": simulation_case.assistant_name,
        "bot_prompt": simulation_case.bot_prompt,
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
    if fact_prompt_text:
        payload["fact_prompt"] = fact_prompt_text
    if update_prompt_text:
        payload["update_prompt"] = update_prompt_text
    return payload


def build_raw_list_payload(
    *,
    simulation_case: SimulationCase,
    group_id: str,
    top_k: int,
    retrieve_type: str,
) -> dict[str, Any]:
    """构造 memory/raw-list 请求体。

    参数：
        simulation_case: 当前会话切片信息。
        group_id: 本次对比运行的隔离 group_id。
        top_k: 最多读取多少条记忆。
        retrieve_type: 记忆层级过滤类型。

    返回值：
        dict[str, Any]: 可直接发送给 `/memory/raw-list` 的 JSON。
    """
    user_id = simulation_case.user_id or simulation_case.conversation_id
    assistant_id = simulation_case.bot_id or simulation_case.conversation_id
    return {
        "log_id": f"{group_id}_raw_list",
        "user_id": user_id,
        "assistant_id": assistant_id,
        "group_id": group_id,
        "product": DEFAULT_PRODUCT,
        "user_name": simulation_case.user_name,
        "bot_name": simulation_case.assistant_name,
        "bot_prompt": simulation_case.bot_prompt,
        "msgs": [],
        "top_k": top_k,
        "retrieve_type": retrieve_type,
        "retrieve_range": "session",
        "query": "",
    }


def post_json(
    *,
    base_url: str,
    path: str,
    payload: dict[str, Any],
    timeout_sec: int = DEFAULT_COMPARE_MEMORY_API_TIMEOUT_SEC,
) -> dict[str, Any]:
    """发送 JSON POST 请求并校验返回值结构。

    参数：
        base_url: server base url。
        path: 接口路径。
        payload: JSON 请求体。
        timeout_sec: 超时时间。

    返回值：
        dict[str, Any]: 接口 JSON 响应。
    """
    response = requests.post(
        f"{base_url.rstrip('/')}{path}",
        json=payload,
        timeout=timeout_sec,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise RuntimeError(f"{path} 返回格式不合法。")
    return result


def read_memory_anchor_state(
    *,
    history_db_path: Path | None,
    user_id: str,
    assistant_id: str,
    group_id: str,
) -> dict[str, Any] | None:
    """从 history sqlite 中读取当前 session 的 memory anchor。

    参数：
        history_db_path: history sqlite 路径；为空时跳过。
        user_id: 用户 ID。
        assistant_id: 助手 ID。
        group_id: 当前对比运行的 group_id。

    返回值：
        dict[str, Any] | None: anchor 当前状态；未命中或未传路径时返回 None。
    """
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


def extract_update_prompt_text(update_log_row: dict[str, Any]) -> str:
    """从 update 阶段 llm log 中提取完整 prompt 文本。

    参数：
        update_log_row: `memory_update` 阶段日志行。

    返回值：
        str: update prompt 文本；缺失时返回空串。
    """
    if not isinstance(update_log_row, dict):
        return ""
    request_payload = update_log_row.get("request")
    if not isinstance(request_payload, dict):
        return ""
    messages = request_payload.get("messages")
    if not isinstance(messages, list) or not messages:
        return ""
    first_message = messages[0]
    if not isinstance(first_message, dict):
        return ""
    return str(first_message.get("content", "")).strip()


def build_llm_log_snapshot(
    *,
    llm_log_file: Path | None,
    user_id: str,
    assistant_id: str,
    group_id: str,
    llm_log_start_row_count: int | None,
    memory_before: list[dict[str, Any]],
    write_api_response: dict[str, Any],
) -> dict[str, Any] | None:
    """从 llm jsonl 中还原本轮 fact/update 调用细节。

    参数：
        llm_log_file: 对应 server 的 llm 日志文件路径；为空时跳过。
        user_id: 用户 ID。
        assistant_id: 助手 ID。
        group_id: 当前对比运行的 group_id。
        llm_log_start_row_count: 写请求发出前的日志行数。
        memory_before: 本轮写入前的记忆快照。
        write_api_response: `/memory/write` 返回值。

    返回值：
        dict[str, Any] | None: LLM 日志还原结果；未传日志文件时返回 None。
    """
    if llm_log_file is None:
        return None
    if not llm_log_file.exists():
        raise click.ClickException(f"llm_log_file 不存在: {llm_log_file}")
    if llm_log_start_row_count is None:
        raise click.ClickException("缺少 llm_log_start_row_count，无法对齐 llm 日志。")

    fact_log_row, update_log_row = wait_for_compare_llm_logs(
        llm_log_file=llm_log_file,
        start_row_count=llm_log_start_row_count,
        user_id=user_id,
        agent_id=assistant_id,
        run_id=group_id,
    )
    fact_raw_response = extract_llm_log_response_text(fact_log_row)
    update_raw_response = extract_llm_log_response_text(update_log_row)
    facts = parse_facts_response(fact_raw_response)
    actions = parse_update_response(update_raw_response)
    update_prompt_text = extract_update_prompt_text(update_log_row)
    prompt_memories = parse_retrieved_old_memories_from_update_prompt(update_prompt_text)
    temp_id_mapping, retrieved_old_memories = resolve_prompt_memory_mapping(prompt_memories, memory_before)
    resolved_actions = resolve_actions_with_local_ids(
        actions,
        temp_id_mapping=temp_id_mapping,
        write_api_response=write_api_response,
    )
    return {
        "fact_log_row": fact_log_row,
        "update_log_row": update_log_row,
        "fact_raw_response": fact_raw_response,
        "update_raw_response": update_raw_response,
        "facts": facts,
        "actions": actions,
        "resolved_actions": resolved_actions,
        "retrieved_old_memories": retrieved_old_memories,
        "update_prompt_text": update_prompt_text,
        "usage": merge_usage_dicts(
            extract_llm_log_usage(fact_log_row),
            extract_llm_log_usage(update_log_row),
        ),
    }


def wait_for_compare_llm_logs(
    *,
    llm_log_file: Path,
    start_row_count: int,
    user_id: str,
    agent_id: str,
    run_id: str,
    timeout_sec: float = DEFAULT_LLM_LOG_POLL_TIMEOUT_SEC,
    poll_interval_sec: float = DEFAULT_LLM_LOG_POLL_INTERVAL_SEC,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """等待当前请求对应的 fact/update 日志到齐。

    参数：
        llm_log_file: 当前 server 的 llm jsonl 路径。
        start_row_count: 发起 write 请求前的日志行数。
        user_id: 用户 ID。
        agent_id: 助手 ID。
        run_id: 当前对比运行的 group_id。
        timeout_sec: 最长等待时间。
        poll_interval_sec: 轮询间隔。

    返回值：
        tuple[dict[str, Any], dict[str, Any]]: fact 行与 update 行；当 fact 结果为空列表时，update 行允许为空字典。
    """
    deadline = time.time() + timeout_sec
    fact_log_row: dict[str, Any] | None = None
    update_log_row: dict[str, Any] | None = None
    while time.time() <= deadline:
        candidate_rows = load_jsonl_rows_lenient(llm_log_file)[start_row_count:]
        if fact_log_row is None:
            fact_log_row = find_llm_log_row_by_request_identity(
                candidate_rows,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                stage="fact_extraction",
            )
        if update_log_row is None:
            update_log_row = find_llm_log_row_by_request_identity(
                candidate_rows,
                user_id=user_id,
                agent_id=agent_id,
                run_id=run_id,
                stage="memory_update",
            )
        if fact_log_row is not None and update_log_row is not None:
            return fact_log_row, update_log_row
        if fact_log_row is not None:
            fact_response = extract_llm_log_response_text(fact_log_row)
            if parse_facts_response(fact_response) == []:
                return fact_log_row, {}
        time.sleep(poll_interval_sec)
    missing: list[str] = []
    if fact_log_row is None:
        missing.append("fact")
    if update_log_row is None:
        missing.append("update")
    raise RuntimeError(f"等待 llm_logs 超时，缺少阶段: {', '.join(missing)}")


def run_one_server_round(
    *,
    server_label: str,
    base_url: str,
    simulation_case: SimulationCase,
    round_index: int,
    messages: list[dict[str, Any]],
    group_id: str,
    fact_prompt_text: str | None,
    update_prompt_text: str | None,
    raw_list_top_k: int,
    retrieve_type: str,
    llm_log_file: Path | None,
    history_db_path: Path | None,
    memory_api_timeout_sec: int,
) -> dict[str, Any]:
    """执行单个 server 的单轮对比，并返回完整证据。

    参数：
        server_label: 当前 server 标签。
        base_url: 当前 server base url。
        simulation_case: 当前会话切片信息。
        round_index: 当前轮次。
        messages: 当前轮消息。
        group_id: 本次对比运行的隔离 group_id。
        fact_prompt_text: 可选 fact prompt 覆盖文本。
        update_prompt_text: 可选 update prompt 覆盖文本。
        raw_list_top_k: raw-list 最多读取多少条记忆。
        retrieve_type: raw-list 的 memory layer 过滤类型。
        llm_log_file: 可选 llm jsonl 路径。
        history_db_path: 可选 history sqlite 路径。
        memory_api_timeout_sec: memory 接口请求超时时间。

    返回值：
        dict[str, Any]: 当前 server 本轮的对比结果。
    """
    user_id = simulation_case.user_id or simulation_case.conversation_id
    assistant_id = simulation_case.bot_id or simulation_case.conversation_id

    raw_list_payload = build_raw_list_payload(
        simulation_case=simulation_case,
        group_id=group_id,
        top_k=raw_list_top_k,
        retrieve_type=retrieve_type,
    )
    memory_before_response = post_json(
        base_url=base_url,
        path="/memory/raw-list",
        payload=raw_list_payload,
        timeout_sec=memory_api_timeout_sec,
    )
    anchor_before = read_memory_anchor_state(
        history_db_path=history_db_path,
        user_id=user_id,
        assistant_id=assistant_id,
        group_id=group_id,
    )

    llm_log_start_row_count = None
    if llm_log_file is not None:
        llm_log_start_row_count = len(load_jsonl_rows_lenient(llm_log_file))

    write_payload = build_write_payload(
        simulation_case=simulation_case,
        round_index=round_index,
        messages=messages,
        group_id=group_id,
        fact_prompt_text=fact_prompt_text,
        update_prompt_text=update_prompt_text,
    )
    write_response = post_json(
        base_url=base_url,
        path="/memory/write",
        payload=write_payload,
        timeout_sec=memory_api_timeout_sec,
    )

    memory_after_response = post_json(
        base_url=base_url,
        path="/memory/raw-list",
        payload=raw_list_payload,
        timeout_sec=memory_api_timeout_sec,
    )
    anchor_after = read_memory_anchor_state(
        history_db_path=history_db_path,
        user_id=user_id,
        assistant_id=assistant_id,
        group_id=group_id,
    )

    memory_before = list(memory_before_response.get("memories", []) or [])
    llm_snapshot = build_llm_log_snapshot(
        llm_log_file=llm_log_file,
        user_id=user_id,
        assistant_id=assistant_id,
        group_id=group_id,
        llm_log_start_row_count=llm_log_start_row_count,
        memory_before=memory_before,
        write_api_response=write_response,
    )

    return {
        "server_label": server_label,
        "base_url": base_url,
        "group_id": group_id,
        "write_payload": write_payload,
        "raw_list_payload": raw_list_payload,
        "memory_before_response": memory_before_response,
        "memory_after_response": memory_after_response,
        "anchor_before": anchor_before,
        "anchor_after": anchor_after,
        "write_response": write_response,
        "llm_snapshot": llm_snapshot,
    }


def run_compare_for_case(
    *,
    input_file: Path,
    simulation_case: SimulationCase,
    left_base_url: str,
    right_base_url: str,
    left_label: str,
    right_label: str,
    fact_prompt_file: Path | None,
    update_prompt_file: Path | None,
    fact_prompt_text: str | None,
    update_prompt_text: str | None,
    raw_list_top_k: int,
    retrieve_type: str,
    left_llm_log_file: Path | None,
    right_llm_log_file: Path | None,
    left_history_db_path: Path | None,
    right_history_db_path: Path | None,
    max_rounds: int,
    window_size: int,
    output_dir: Path,
    memory_api_timeout_sec: int,
    progress_callback: Callable[[], None] | None = None,
) -> Path:
    """执行单个 conversation 的双 server 对比，并写出独立结果文件。

    参数：
        simulation_case: 当前会话切片信息。
        left_base_url: 左侧 server base url。
        right_base_url: 右侧 server base url。
        left_label: 左侧 server 标签。
        right_label: 右侧 server 标签。
        fact_prompt_file: 可选 fact prompt 文件路径。
        update_prompt_file: 可选 update prompt 文件路径。
        fact_prompt_text: 可选 fact prompt 覆写文本。
        update_prompt_text: 可选 update prompt 覆写文本。
        raw_list_top_k: raw-list 最多读取多少条记忆。
        retrieve_type: raw-list 读取的层级类型。
        left_llm_log_file: 左侧 llm 日志路径。
        right_llm_log_file: 右侧 llm 日志路径。
        left_history_db_path: 左侧 history sqlite 路径。
        right_history_db_path: 右侧 history sqlite 路径。
        max_rounds: 最多回放多少轮。
        window_size: 每轮消息窗口大小。
        output_dir: 结果输出目录。
        memory_api_timeout_sec: memory 接口请求超时时间。
        progress_callback: 每完成一轮时的进度回调。

    返回值：
        Path: 当前 conversation 的结果文件路径。
    """
    # 用户决策点：批量调试场景下也保持“每个 conversation 一个独立文件”，便于后续单独打开和反复对比。
    compare_token = build_compare_token(
        conversation_id=simulation_case.conversation_id,
        left_label=left_label,
        right_label=right_label,
        window_size=window_size,
        max_rounds=max_rounds,
    )

    rounds: list[dict[str, Any]] = []
    for round_item in simulation_case.rounds:
        left_group_id = f"{compare_token}__{safe_slug(left_label, 'left')}"
        right_group_id = f"{compare_token}__{safe_slug(right_label, 'right')}"
        # 用户决策点：同一轮左右 server 必须并发请求；否则会出现“左侧全做完才开始右侧”，和真实横向对比目标不一致。
        with ThreadPoolExecutor(max_workers=2) as round_executor:
            future_to_side = {
                round_executor.submit(
                    run_one_server_round,
                    server_label=left_label,
                    base_url=left_base_url,
                    simulation_case=simulation_case,
                    round_index=round_item.round_index,
                    messages=round_item.messages,
                    group_id=left_group_id,
                    fact_prompt_text=fact_prompt_text,
                    update_prompt_text=update_prompt_text,
                    raw_list_top_k=raw_list_top_k,
                    retrieve_type=retrieve_type,
                    llm_log_file=left_llm_log_file,
                    history_db_path=left_history_db_path,
                    memory_api_timeout_sec=memory_api_timeout_sec,
                ): left_label,
                round_executor.submit(
                    run_one_server_round,
                    server_label=right_label,
                    base_url=right_base_url,
                    simulation_case=simulation_case,
                    round_index=round_item.round_index,
                    messages=round_item.messages,
                    group_id=right_group_id,
                    fact_prompt_text=fact_prompt_text,
                    update_prompt_text=update_prompt_text,
                    raw_list_top_k=raw_list_top_k,
                    retrieve_type=retrieve_type,
                    llm_log_file=right_llm_log_file,
                    history_db_path=right_history_db_path,
                    memory_api_timeout_sec=memory_api_timeout_sec,
                ): right_label,
            }
            round_results: dict[str, dict[str, Any]] = {}
            for future in as_completed(future_to_side):
                side_label = future_to_side[future]
                round_results[side_label] = future.result()
        round_payload = {
            "round_index": round_item.round_index,
            "messages": round_item.messages,
            "input_text": round_item.input_text,
            left_label: round_results[left_label],
            right_label: round_results[right_label],
        }
        rounds.append(round_payload)
        if progress_callback is not None:
            progress_callback()

    output_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_file": input_file.as_posix(),
        "conversation_id": simulation_case.conversation_id,
        "case_id": simulation_case.case_id,
        "user_id": simulation_case.user_id,
        "bot_id": simulation_case.bot_id,
        "user_name": simulation_case.user_name,
        "assistant_name": simulation_case.assistant_name,
        "window_size": simulation_case.window_size,
        "max_rounds": max_rounds,
        "compare_token": compare_token,
        "fact_prompt_file": None if fact_prompt_file is None else fact_prompt_file.as_posix(),
        "update_prompt_file": None if update_prompt_file is None else update_prompt_file.as_posix(),
        "left_label": left_label,
        "right_label": right_label,
        "left_base_url": left_base_url,
        "right_base_url": right_base_url,
        "left_llm_log_file": None if left_llm_log_file is None else left_llm_log_file.as_posix(),
        "right_llm_log_file": None if right_llm_log_file is None else right_llm_log_file.as_posix(),
        "left_history_db_path": None if left_history_db_path is None else left_history_db_path.as_posix(),
        "right_history_db_path": None if right_history_db_path is None else right_history_db_path.as_posix(),
        "rounds": rounds,
    }
    output_file = output_dir / f"{compare_token}.json"
    write_json(output_file, output_payload)
    return output_file


@click.command()
@click.option("--input-file", default=DEFAULT_INPUT_FILE, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--conversation-id", default=None, help="要对比的 conversation_id。")
@click.option("--max-size", default=None, type=int, help="随机抽样多少个 conversation；与 --conversation-id 互斥。")
@click.option("--seed", default=None, type=int, help="随机抽样种子，仅在 --max-size 下生效。")
@click.option("--left-base-url", required=True, help="左侧 server 的 base url。")
@click.option("--right-base-url", required=True, help="右侧 server 的 base url。")
@click.option("--left-label", default=DEFAULT_LEFT_LABEL, show_default=True, help="左侧 server 标签。")
@click.option("--right-label", default=DEFAULT_RIGHT_LABEL, show_default=True, help="右侧 server 标签。")
@click.option("--fact-prompt-file", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="可选：对两个 server 同时覆写的 fact prompt 文件。")
@click.option("--update-prompt-file", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="可选：对两个 server 同时覆写的 update prompt 文件。")
@click.option("--left-llm-log-file", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="可选：左侧 server 的 llm jsonl 日志路径。")
@click.option("--right-llm-log-file", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="可选：右侧 server 的 llm jsonl 日志路径。")
@click.option("--left-history-db-path", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="可选：左侧 server 的 history sqlite 路径，用于读取 memory_anchor_state。")
@click.option("--right-history-db-path", default=None, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="可选：右侧 server 的 history sqlite 路径，用于读取 memory_anchor_state。")
@click.option("--max-rounds", default=DEFAULT_MAX_ROUNDS, show_default=True, type=int, help="最多回放多少轮。")
@click.option("--window-size", default=DEFAULT_WINDOW_SIZE, show_default=True, type=int, help="每轮消息窗口大小。")
@click.option("--max-workers", default=DEFAULT_MAX_WORKERS, show_default=True, type=int, help="批量模式下按 conversation 并发的 worker 数。")
@click.option(
    "--memory-api-timeout-sec",
    default=DEFAULT_COMPARE_MEMORY_API_TIMEOUT_SEC,
    show_default=True,
    type=int,
    help="memory 接口请求超时时间，单位秒。",
)
@click.option("--use-filp-prefix/--no-use-filp-prefix", default=True, show_default=True, help="是否沿用原始数据里的 user_name / bot_name 前缀。")
@click.option("--raw-list-top-k", default=DEFAULT_RAW_LIST_TOP_K, show_default=True, type=int, help="每次 raw-list 最多读取多少条记忆。")
@click.option(
    "--retrieve-type",
    default="fact",
    show_default=True,
    type=click.Choice(["fact", "timeline", "all"], case_sensitive=False),
    help="raw-list 时读取哪一层记忆。",
)
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
def main(
    input_file: Path,
    conversation_id: str | None,
    max_size: int | None,
    seed: int | None,
    left_base_url: str,
    right_base_url: str,
    left_label: str,
    right_label: str,
    fact_prompt_file: Path | None,
    update_prompt_file: Path | None,
    left_llm_log_file: Path | None,
    right_llm_log_file: Path | None,
    left_history_db_path: Path | None,
    right_history_db_path: Path | None,
    max_rounds: int,
    window_size: int,
    max_workers: int,
    memory_api_timeout_sec: int,
    use_filp_prefix: bool,
    raw_list_top_k: int,
    retrieve_type: str,
    output_dir: Path,
) -> None:
    """对单个或一批 conversation 调用两个 light_memory server，按轮生成横向对比结果。"""
    if not looks_like_http_url(left_base_url):
        raise click.ClickException("--left-base-url 必须是 http(s) url。")
    if not looks_like_http_url(right_base_url):
        raise click.ClickException("--right-base-url 必须是 http(s) url。")
    if bool(conversation_id) == bool(max_size is not None):
        raise click.ClickException("--conversation-id 与 --max-size 必须二选一。")
    if max_rounds <= 0:
        raise click.ClickException("--max-rounds 必须大于 0。")
    if window_size <= 0:
        raise click.ClickException("--window-size 必须大于 0。")
    if max_workers <= 0:
        raise click.ClickException("--max-workers 必须大于 0。")
    if memory_api_timeout_sec <= 0:
        raise click.ClickException("--memory-api-timeout-sec 必须大于 0。")
    if raw_list_top_k <= 0:
        raise click.ClickException("--raw-list-top-k 必须大于 0。")

    fact_prompt_text = read_prompt_text(fact_prompt_file)
    update_prompt_text = read_prompt_text(update_prompt_file)
    output_dir.mkdir(parents=True, exist_ok=True)

    if conversation_id:
        simulation_cases = [
            resolve_single_simulation_case(
                input_file=input_file,
                conversation_id=conversation_id,
                max_rounds=max_rounds,
                window_size=window_size,
                use_filp_prefix=use_filp_prefix,
            )
        ]
    else:
        simulation_cases = resolve_sampled_simulation_cases(
            input_file=input_file,
            max_size=int(max_size or 0),
            max_rounds=max_rounds,
            window_size=window_size,
            use_filp_prefix=use_filp_prefix,
            seed=seed,
        )

    output_files: list[Path | None] = [None] * len(simulation_cases)
    failed_cases: list[dict[str, Any]] = []
    total_rounds = sum(len(case.rounds) for case in simulation_cases)
    progress_lock = Lock()
    progress = tqdm(total=total_rounds, desc="compare rounds", unit="round", leave=True)

    def update_progress() -> None:
        with progress_lock:
            progress.update(1)

    try:
        if len(simulation_cases) == 1:
            output_files[0] = run_compare_for_case(
                input_file=input_file,
                simulation_case=simulation_cases[0],
                left_base_url=left_base_url,
                right_base_url=right_base_url,
                left_label=left_label,
                right_label=right_label,
                fact_prompt_file=fact_prompt_file,
                update_prompt_file=update_prompt_file,
                fact_prompt_text=fact_prompt_text,
                update_prompt_text=update_prompt_text,
                raw_list_top_k=raw_list_top_k,
                retrieve_type=retrieve_type,
                left_llm_log_file=left_llm_log_file,
                right_llm_log_file=right_llm_log_file,
                left_history_db_path=left_history_db_path,
                right_history_db_path=right_history_db_path,
                max_rounds=max_rounds,
                window_size=window_size,
                output_dir=output_dir,
                memory_api_timeout_sec=memory_api_timeout_sec,
                progress_callback=update_progress,
            )
            click.echo(output_files[0].as_posix())
        else:
            worker_count = min(max_workers, len(simulation_cases))
            # 用户决策点：并发只放在 conversation 顶层；单个 conversation 内部仍保持轮次顺序，避免打乱多轮演化状态。
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                future_to_index = {
                    executor.submit(
                        run_compare_for_case,
                        input_file=input_file,
                        simulation_case=simulation_case,
                        left_base_url=left_base_url,
                        right_base_url=right_base_url,
                        left_label=left_label,
                        right_label=right_label,
                        fact_prompt_file=fact_prompt_file,
                        update_prompt_file=update_prompt_file,
                        fact_prompt_text=fact_prompt_text,
                        update_prompt_text=update_prompt_text,
                        raw_list_top_k=raw_list_top_k,
                        retrieve_type=retrieve_type,
                        left_llm_log_file=left_llm_log_file,
                        right_llm_log_file=right_llm_log_file,
                        left_history_db_path=left_history_db_path,
                        right_history_db_path=right_history_db_path,
                        max_rounds=max_rounds,
                        window_size=window_size,
                        output_dir=output_dir,
                        memory_api_timeout_sec=memory_api_timeout_sec,
                        progress_callback=update_progress,
                    ): index
                    for index, simulation_case in enumerate(simulation_cases)
                }
                for future in as_completed(future_to_index):
                    index = future_to_index[future]
                    simulation_case = simulation_cases[index]
                    try:
                        output_files[index] = future.result()
                        click.echo(output_files[index].as_posix())
                    except Exception as exc:
                        # 用户决策点：批量调试时单个 conversation 超时或失败不应中断整批；这里保留已完成结果并记录失败项。
                        failed_case = {
                            "conversation_id": simulation_case.conversation_id,
                            "case_id": simulation_case.case_id,
                            "error_type": type(exc).__name__,
                            "error_message": str(exc),
                        }
                        failed_cases.append(failed_case)
                        click.echo(
                            f"[failed] conversation_id={simulation_case.conversation_id} "
                            f"error_type={failed_case['error_type']} error={failed_case['error_message']}",
                            err=True,
                        )
    finally:
        progress.close()

    resolved_output_files = [path for path in output_files if path is not None]

    if len(simulation_cases) > 1:
        batch_token = build_batch_token(
            left_label=left_label,
            right_label=right_label,
            max_size=len(resolved_output_files),
            seed=seed,
            window_size=window_size,
            max_rounds=max_rounds,
        )
        batch_summary_file = output_dir / f"{batch_token}.json"
        batch_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "type": "compare_batch",
            "input_file": input_file.as_posix(),
            "max_size": len(resolved_output_files),
            "seed": seed,
            "max_rounds": max_rounds,
            "window_size": window_size,
            "max_workers": max_workers,
            "memory_api_timeout_sec": memory_api_timeout_sec,
            "left_label": left_label,
            "right_label": right_label,
            "left_base_url": left_base_url,
            "right_base_url": right_base_url,
            "fact_prompt_file": None if fact_prompt_file is None else fact_prompt_file.as_posix(),
            "update_prompt_file": None if update_prompt_file is None else update_prompt_file.as_posix(),
            "compare_files": [path.as_posix() for path in resolved_output_files],
            "conversation_ids": [case.conversation_id for case in simulation_cases],
            "failed_cases": failed_cases,
        }
        write_json(batch_summary_file, batch_payload)
        click.echo(batch_summary_file.as_posix())


if __name__ == "__main__":
    main()
