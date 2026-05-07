from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import os
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import click
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import requests
from pytools.deduplicate_text import deduplicate_texts
from pytools.tools import save2jsonl, yield_jsonl
from tqdm import tqdm

from src.experiment_protocol.io import write_json
from src.fact_prompt_lab.renderer import render_official_messages
from src.shared_env import load_root_env


DEFAULT_INPUT_FILE = Path("/data3/public/data/flipped/train_data/long_context_175/conv_raw_slice")
DEFAULT_PROMPT_FILE = Path("prompts/fact_lab/v2.3.txt")
DEFAULT_OUTPUT_FILE_NAME = "filp_mem0_fact_extract_w10_part2.jsonl"
DEFAULT_WINDOW_SIZE = 10
DEBUG_MAX_CONVERSATIONS = 100
DEFAULT_MERGE_OUTPUT_DIR = Path("tmp/light_filp_offline_v0")
DEFAULT_DONE_FILE_1 = Path("/data/shi/gen/filp_mem0_fact_extract_w10.jsonl.done")
DEFAULT_DONE_FILE_2 = Path("/data/shi/gen/filp_mem0_fact_extract_w10_part2.jsonl.done")
DEFAULT_VDBENCH_DATASET_DIR = Path("/tmp/vectordb_bench/dataset/openai/openai_small_50k")
DEFAULT_MERGE_HISTORY_OUTPUT_DIR = Path("tmp/light_filp_history_v0")
DEFAULT_HISTORY_CHUNK_SIZE = 1
DEFAULT_EMBEDDING_BASE_URL = "http://192.168.12.229:8991/v1/embeddings"
DEFAULT_EMBEDDING_MODEL = "text-embedding-v4"
DEFAULT_EMBEDDING_DIMENSIONS = 1024
DEFAULT_EMBEDDING_MAX_BATCH_SIZE = 10
DEFAULT_EMBEDDING_MAX_WORKERS = 10
DEFAULT_EMBEDDING_PRICE_PER_MILLION_TOKENS = 0.5
DEFAULT_MERGE_DEBUG_MAX_ROWS = 5000
DEFAULT_SAMPLE_CASE_COUNT = 10
DEFAULT_SAMPLE_NEIGHBOR_COUNT = 20
DEFAULT_DEDUP_THRESH = 0.85
DEFAULT_TEST_RATIO = 0.05
DEFAULT_TOP_K = 20
DEFAULT_NEIGHBORS_NUM_THREADS = 20
DEFAULT_NEIGHBOR_QUERY_BATCH_SIZE = 1024
DEFAULT_SPLIT_SEED = 74751


load_root_env()


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx: click.Context) -> None:
    """mem0 fact extract task 相关工具。"""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


def resolve_input_files(input_file: Path) -> list[Path]:
    if input_file.is_file():
        return [input_file]
    if input_file.is_dir():
        return sorted(
            path
            for path in input_file.iterdir()
            if path.is_file() and "jsonl" in path.name.lower()
        )
    raise click.ClickException(f"输入路径不存在或既不是文件也不是目录: {input_file}")


def extract_system_prompt(raw_prompt: Any) -> str:
    prompt = str(raw_prompt or "").strip()
    if not prompt:
        return ""
    start_marker = "<|im_start|>system"
    end_marker = "<|im_end|>"
    if start_marker not in prompt:
        return prompt
    start = prompt.find(start_marker) + len(start_marker)
    tail = prompt[start:].lstrip("\n")
    end = tail.find(end_marker)
    if end < 0:
        return tail.strip()
    return tail[:end].strip()


def extract_message_content(message: dict[str, Any]) -> str:
    text = message.get("text")
    if text is not None:
        normalized_text = str(text or "").strip()
        if normalized_text:
            return normalized_text

    content = message.get("content")
    if isinstance(content, str):
        stripped_content = content.strip()
    else:
        stripped_content = str(content or "").strip()
    if not stripped_content:
        return ""
    if message.get("content_type") != 4:
        return stripped_content
    try:
        payload = json.loads(stripped_content)
    except json.JSONDecodeError:
        return stripped_content
    if isinstance(payload, dict):
        for key in ("content", "text"):
            nested_value = payload.get(key)
            if nested_value is not None:
                nested_text = str(nested_value).strip()
                if nested_text:
                    return nested_text
    return stripped_content


def normalize_turn(message: dict[str, Any]) -> dict[str, str] | None:
    identify = str(message.get("identify", "")).strip().lower()
    from_user = message.get("from_user")
    role = ""
    if from_user is True or identify == "user":
        role = "user"
    elif from_user is False or identify == "bot":
        role = "assistant"
    if not role:
        return None
    content = extract_message_content(message)
    if not content:
        return None
    return {"role": role, "content": content}


def build_conversation_id(
    row: dict[str, Any],
    row_index: int,
    *,
    source_name: str | None = None,
) -> str:
    user_id = str(row.get("user_id", "")).strip()
    bot_id = str(row.get("bot_id", "")).strip()
    if user_id and bot_id:
        return f"{user_id}|{bot_id}"
    source_label = (source_name or "unknown").strip() or "unknown"
    return f"{source_label}|row_{row_index:06d}"


def build_window_10_tasks(
    row: dict[str, Any],
    row_index: int,
    *,
    source_name: str | None = None,
) -> list[dict[str, Any]]:
    system_prompt = None
    turns = [turn for message in row.get("messages", []) if isinstance(message, dict) for turn in [normalize_turn(message)] if turn]
    if not turns:
        return []

    conversation_id = build_conversation_id(row, row_index, source_name=source_name)
    tasks: list[dict[str, Any]] = []
    for chunk_index, start in enumerate(range(0, len(turns), DEFAULT_WINDOW_SIZE), start=1):
        chunk_turns = turns[start : start + DEFAULT_WINDOW_SIZE]
        if not chunk_turns:
            continue
        prompt_messages = ([{"role": "system", "content": system_prompt}] if system_prompt else []) + chunk_turns
        tasks.append(
            {
                "prompt": f"Input:\n{render_official_messages(prompt_messages)}",
                "conversation_id": conversation_id,
                "chunk_index": chunk_index,
                "source_row_index": row_index,
                "user_id": str(row.get("user_id", "")).strip(),
                "bot_id": str(row.get("bot_id", "")).strip(),
                "ingest_mode": "window_10",
                "window_size": DEFAULT_WINDOW_SIZE,
                "message_count": len(chunk_turns),
                "system_prompt_included": bool(system_prompt),
            }
        )
    return tasks


def merge_consecutive_turns(turns: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    for turn in turns:
        if not merged or merged[-1]["role"] != turn["role"]:
            merged.append(dict(turn))
            continue
        merged[-1]["content"] = f'{merged[-1]["content"]}\n\n{turn["content"]}'.strip()
    return merged


def build_user_assistant_pairs(turns: list[dict[str, str]]) -> list[list[dict[str, str]]]:
    merged_turns = merge_consecutive_turns(turns)
    first_user_index = next((index for index, turn in enumerate(merged_turns) if turn["role"] == "user"), None)
    if first_user_index is None:
        return []

    pairs: list[list[dict[str, str]]] = []
    candidate_turns = merged_turns[first_user_index:]
    for index in range(0, len(candidate_turns) - 1, 2):
        current_turn = candidate_turns[index]
        next_turn = candidate_turns[index + 1]
        if current_turn["role"] != "user" or next_turn["role"] != "assistant":
            continue
        pairs.append([current_turn, next_turn])
    return pairs


def build_history_chunk_rows(
    row: dict[str, Any],
    row_index: int,
    *,
    chunk_size: int,
    source_name: str | None = None,
) -> list[dict[str, Any]]:
    turns = [turn for message in row.get("messages", []) if isinstance(message, dict) for turn in [normalize_turn(message)] if turn]
    if not turns:
        return []

    pairs = build_user_assistant_pairs(turns)
    if not pairs:
        return []

    conversation_id = build_conversation_id(row, row_index, source_name=source_name)
    chunk_rows: list[dict[str, Any]] = []
    for chunk_index, start in enumerate(range(0, len(pairs), chunk_size), start=1):
        chunk_pairs = pairs[start : start + chunk_size]
        if not chunk_pairs:
            continue
        chunk_messages = [message for pair in chunk_pairs for message in pair]
        chunk_rows.append(
            {
                "conversation_id": conversation_id,
                "user_id": str(row.get("user_id", "")).strip(),
                "bot_id": str(row.get("bot_id", "")).strip(),
                "source_row_index": row_index,
                "chunk_index": chunk_index,
                "pair_start_index": start + 1,
                "pair_count": len(chunk_pairs),
                "message_count": len(chunk_messages),
                "fact_text": render_official_messages(chunk_messages),
                "ingest_mode": "history_pair_chunk",
                "chunk_size": chunk_size,
            }
        )
    return chunk_rows


def build_gen_config(prompt_file: Path, model_keywords: str) -> dict[str, Any]:
    return {
        "system_prompt": prompt_file.read_text(encoding="utf-8"),
        "require_keys": ["facts"],
        "gen_type": "dict",
        "generate_config": {
            "temperature": 1,
            "max_tokens": 4096,
            "n": 1,
        },
        "model_keywords": model_keywords,
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


@click.command(name="build_tasks")
@click.option(
    "--input-file",
    default=DEFAULT_INPUT_FILE,
    show_default=True,
    type=click.Path(exists=True, path_type=Path),
    help="输入 jsonl 文件，或包含 jsonl 关键词文件名的目录。",
)
@click.option("--output-dir", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option(
    "--prompt-file",
    default=DEFAULT_PROMPT_FILE,
    show_default=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@click.option("--model-keywords", default="", show_default=True, help="写入 auto_llm_gen 的 config；通常可在运行时用 --target_model 覆盖。")
@click.option("--max-size", type=int, default=None, help="最多处理多少个 conversation。")
@click.option("--debug", is_flag=True, help="只生成最小调试任务，用最终输出做链路验证。")
def build_tasks(
    input_file: Path,
    output_dir: Path,
    prompt_file: Path,
    model_keywords: str,
    max_size: int | None,
    debug: bool,
) -> None:
    effective_max_size = max_size
    if debug:
        effective_max_size = min(max_size or DEBUG_MAX_CONVERSATIONS, DEBUG_MAX_CONVERSATIONS)

    output_dir.mkdir(parents=True, exist_ok=True)
    task_path = output_dir / DEFAULT_OUTPUT_FILE_NAME
    config_path = output_dir / DEFAULT_OUTPUT_FILE_NAME.replace(".jsonl", ".json.config")

    tasks: list[dict[str, Any]] = []
    conversation_count = 0
    skipped_conversation_count = 0

    input_files = resolve_input_files(input_file)
    for current_input_file in input_files:
        for row_index, row in enumerate(yield_jsonl(current_input_file), start=1):
            if effective_max_size is not None and conversation_count >= effective_max_size:
                break
            row_tasks = build_window_10_tasks(
                row,
                row_index,
                source_name=current_input_file.name,
            )
            if not row_tasks:
                skipped_conversation_count += 1
                continue
            conversation_count += 1
            tasks.extend(row_tasks)
        if effective_max_size is not None and conversation_count >= effective_max_size:
            break

    if not tasks:
        raise click.ClickException("没有生成任何 fact extract tasks。")

    write_jsonl(task_path, tasks)
    write_json(config_path, build_gen_config(prompt_file, model_keywords))

    click.echo(f"Build completed: {task_path}")
    click.echo(f"config_file = {config_path}")
    click.echo(f"conversation_count = {conversation_count}")
    click.echo(f"task_count = {len(tasks)}")
    click.echo(f"skipped_conversation_count = {skipped_conversation_count}")


def iter_done_rows(path: Path, *, debug: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row_index, row in enumerate(yield_jsonl(path), start=1):
        if debug and row_index > DEFAULT_MERGE_DEBUG_MAX_ROWS:
            break
        rows.append(row)
    return rows


def build_percentile_stats(values: list[int]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "min": 0,
            "max": 0,
            "avg": 0.0,
            "p10": 0.0,
            "p50": 0.0,
            "p90": 0.0,
        }
    numbers = np.asarray(values, dtype=np.float64)
    return {
        "count": len(values),
        "min": int(numbers.min()),
        "max": int(numbers.max()),
        "avg": round(float(numbers.mean()), 4),
        "p10": round(float(np.percentile(numbers, 10)), 4),
        "p50": round(float(np.percentile(numbers, 50)), 4),
        "p90": round(float(np.percentile(numbers, 90)), 4),
    }


def collect_history_chunk_rows(
    input_file: Path,
    *,
    chunk_size: int,
    max_size: int | None,
    max_chunk_size: int | None,
    debug: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if chunk_size <= 0:
        raise click.ClickException("--chunk-size 必须大于 0。")
    if max_size is not None and max_size <= 0:
        raise click.ClickException("--max-size 必须大于 0。")
    if max_chunk_size is not None and max_chunk_size <= 0:
        raise click.ClickException("--max-chunk-size 必须大于 0。")

    rows: list[dict[str, Any]] = []
    conversation_count = 0
    skipped_conversation_count = 0
    total_pair_count = 0
    debug_row_count = 0
    input_files = resolve_input_files(input_file)
    for current_input_file in input_files:
        for row_index, row in enumerate(yield_jsonl(current_input_file), start=1):
            debug_row_count += 1
            if debug and debug_row_count > DEFAULT_MERGE_DEBUG_MAX_ROWS:
                break
            if max_size is not None and conversation_count >= max_size:
                break
            chunk_rows = build_history_chunk_rows(
                row,
                row_index,
                chunk_size=chunk_size,
                source_name=current_input_file.name,
            )
            if not chunk_rows:
                skipped_conversation_count += 1
                continue
            if max_chunk_size is not None:
                chunk_rows = chunk_rows[:max_chunk_size]
            conversation_count += 1
            rows.extend(chunk_rows)
            total_pair_count += sum(int(item["pair_count"]) for item in chunk_rows)
        if debug and debug_row_count > DEFAULT_MERGE_DEBUG_MAX_ROWS:
            break
        if max_size is not None and conversation_count >= max_size:
            break

    chunk_counts_by_conversation = Counter(row["conversation_id"] for row in rows)
    return rows, {
        "conversation_count": conversation_count,
        "skipped_conversation_count": skipped_conversation_count,
        "chunk_count": len(rows),
        "total_pair_count": total_pair_count,
        "vector_count": len(rows),
        "conversation_chunk_count_stats": build_percentile_stats(
            list(chunk_counts_by_conversation.values())
        ),
    }


def normalize_fact_text(text: Any) -> str:
    return str(text or "").strip()


def try_parse_result_payload(raw_result: Any) -> tuple[list[str], str | None]:
    if raw_result is None:
        return [], "missing_res"

    payload = raw_result
    if isinstance(payload, dict):
        facts = payload.get("facts")
        if not isinstance(facts, list):
            return [], "res_facts_not_list"
        cleaned = [normalize_fact_text(item) for item in facts]
        return [item for item in cleaned if item], None

    if not isinstance(payload, str):
        return [], f"unsupported_res_type:{type(payload).__name__}"

    text = payload.strip()
    if not text:
        return [], "empty_res_string"

    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_]*\n", "", text)
        text = re.sub(r"\n```$", "", text)

    parse_candidates = [text]
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace >= 0 and last_brace > first_brace:
        parse_candidates.append(text[first_brace : last_brace + 1])

    for candidate in parse_candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        facts = parsed.get("facts") if isinstance(parsed, dict) else None
        if not isinstance(facts, list):
            return [], "parsed_res_without_facts_list"
        cleaned = [normalize_fact_text(item) for item in facts]
        return [item for item in cleaned if item], None

    return [], "json_parse_failed"


def collect_fact_rows(done_files: list[Path], *, debug: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    parsed_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    for done_file in done_files:
        rows = iter_done_rows(done_file, debug=debug)
        for source_line_index, row in enumerate(
            tqdm(rows, desc=f"parse_rows:{done_file.name}"),
            start=1,
        ):
            facts, error_reason = try_parse_result_payload(row.get("res"))
            base_item = {
                "source_file": done_file.as_posix(),
                "source_line_index": source_line_index,
                "conversation_id": str(row.get("conversation_id", "")).strip(),
                "user_id": str(row.get("user_id", "")).strip(),
                "bot_id": str(row.get("bot_id", "")).strip(),
                "chunk_index": row.get("chunk_index"),
                "model_info": row.get("model_info"),
            }
            if error_reason is not None:
                failed_rows.append(
                    {
                        **base_item,
                        "error_reason": error_reason,
                        "res_preview": str(row.get("res"))[:1000],
                    }
                )
                continue
            if not facts:
                failed_rows.append(
                    {
                        **base_item,
                        "error_reason": "empty_facts",
                        "res_preview": str(row.get("res"))[:1000],
                    }
                )
                continue
            for fact_index, fact_text in enumerate(facts, start=1):
                parsed_rows.append(
                    {
                        **base_item,
                        "fact_index": fact_index,
                        "fact_text": fact_text,
                    }
                )
    return parsed_rows, failed_rows


def deduplicate_conversation_facts(fact_rows: list[dict[str, Any]], *, dist_thresh: float) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in fact_rows:
        grouped.setdefault(row["conversation_id"], []).append(row)

    deduplicated_rows: list[dict[str, Any]] = []
    for conversation_id, rows in tqdm(grouped.items(), desc="dedup_conversations"):
        rows.sort(
            key=lambda item: (
                item.get("chunk_index") or 0,
                item.get("fact_index") or 0,
                item["fact_text"].lower(),
            )
        )
        selected_rows = deduplicate_texts(
            rows,
            dist_thresh=dist_thresh,
            text_key=lambda item: item["fact_text"],
        )
        for row in selected_rows:
            deduplicated_rows.append(
                {
                    **row,
                    "conversation_id": conversation_id,
                }
            )
    deduplicated_rows.sort(
        key=lambda item: (
            item["conversation_id"],
            item.get("chunk_index") or 0,
            item.get("fact_index") or 0,
            item["fact_text"].lower(),
        )
    )
    return deduplicated_rows


def assign_fact_ids(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    assigned_rows: list[dict[str, Any]] = []
    for fact_id, row in enumerate(rows):
        assigned_rows.append(
            {
                **row,
                "id": fact_id,
            }
        )
    return assigned_rows


def filter_rows_by_max_conversations(
    rows: list[dict[str, Any]],
    *,
    max_size: int | None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if max_size is None:
        return rows, {
            "max_size": None,
            "conversation_count": len({row["conversation_id"] for row in rows}),
            "vector_count": len(rows),
            "avg_conversation_vector_ratio": None,
        }
    if max_size <= 0:
        raise click.ClickException("--max-size 必须大于 0。")

    selected_conversation_ids: list[str] = []
    selected_conversation_set: set[str] = set()
    for row in rows:
        conversation_id = row["conversation_id"]
        if conversation_id in selected_conversation_set:
            continue
        selected_conversation_ids.append(conversation_id)
        selected_conversation_set.add(conversation_id)
        if len(selected_conversation_ids) >= max_size:
            break

    filtered_rows = [row for row in rows if row["conversation_id"] in selected_conversation_set]
    vector_count = len(filtered_rows)
    if not selected_conversation_ids or vector_count == 0:
        avg_ratio = 0.0
    else:
        conversation_counts = Counter(row["conversation_id"] for row in filtered_rows)
        conversation_ratios = [conversation_counts[conversation_id] / vector_count for conversation_id in selected_conversation_ids]
        avg_ratio = sum(conversation_ratios) / len(conversation_ratios)
    return filtered_rows, {
        "max_size": max_size,
        "conversation_count": len(selected_conversation_ids),
        "vector_count": vector_count,
        "avg_conversation_vector_ratio": avg_ratio,
    }


def split_train_test(
    rows: list[dict[str, Any]],
    *,
    test_ratio: float,
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row["conversation_id"], []).append(row)

    train_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    for conversation_id, conv_rows in tqdm(grouped.items(), desc="split_train_test"):
        shuffled_rows = list(conv_rows)
        local_seed = int(hashlib.md5(f"{seed}:{conversation_id}".encode("utf-8")).hexdigest()[:8], 16)
        random.Random(local_seed).shuffle(shuffled_rows)
        if len(shuffled_rows) <= 1:
            train_rows.extend(shuffled_rows)
            continue
        test_count = max(1, int(math.ceil(len(shuffled_rows) * test_ratio)))
        test_count = min(test_count, len(shuffled_rows) - 1)
        test_rows.extend(shuffled_rows[:test_count])
        train_rows.extend(shuffled_rows[test_count:])
    train_rows.sort(key=lambda item: item["id"])
    test_rows.sort(key=lambda item: item["id"])
    return train_rows, test_rows


def resolve_embedding_headers(base_url: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if "dashscope.aliyuncs.com" not in base_url:
        return headers
    api_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 DASHSCOPE_API_KEY，无法调用阿里云 embedding 服务。")
    headers["Authorization"] = f"Bearer {api_key}"
    return headers


def is_local_embedding_url(base_url: str) -> bool:
    parsed = urlparse(base_url)
    hostname = (parsed.hostname or "").strip().lower()
    if hostname in {"127.0.0.1", "localhost", "0.0.0.0"}:
        return True
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local


def resolve_local_models_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if not parsed.scheme or not parsed.netloc:
        raise click.ClickException(f"embedding_url 非法，无法解析模型列表地址: {base_url}")
    path = parsed.path.rstrip("/")
    if path.endswith("/embeddings"):
        path = path[: -len("/embeddings")]
    return parsed._replace(path=f"{path}/models", params="", query="", fragment="").geturl()


def fetch_local_embedding_models(base_url: str, timeout_sec: int) -> list[str]:
    models_url = resolve_local_models_url(base_url)
    response = requests.get(models_url, timeout=timeout_sec)
    response.raise_for_status()
    payload = response.json()
    data = payload.get("data", [])
    model_ids = [str(item.get("id", "")).strip() for item in data if isinstance(item, dict) and str(item.get("id", "")).strip()]
    if not model_ids:
        raise click.ClickException(f"本地 embedding 服务未返回可用模型: {models_url}")
    return model_ids


def resolve_embedding_runtime_config(
    *,
    base_url: str,
    model: str,
    dimensions: int | None,
    timeout_sec: int,
) -> tuple[str, int | None]:
    if not is_local_embedding_url(base_url):
        return model, dimensions

    available_models = fetch_local_embedding_models(base_url, timeout_sec=timeout_sec)
    selected_model = model.strip() if model.strip() else available_models[0]
    if selected_model not in available_models:
        selected_model = available_models[0]

    click.echo(f"detected_local_embedding_models = {', '.join(available_models)}")
    click.confirm(f"检测到本地 embedding 服务，使用模型 {selected_model} 继续？", default=True, abort=True)
    return selected_model, None


def fetch_embeddings(
    texts: list[str],
    *,
    base_url: str,
    model: str,
    dimensions: int | None,
    batch_size: int,
    max_workers: int,
    timeout_sec: int,
) -> tuple[np.ndarray, dict[str, int]]:
    """按批并发请求 embedding，并按输入顺序回收结果与 usage 统计。"""
    if not texts:
        return np.empty((0, 0), dtype=np.float32), {"request_count": 0, "prompt_tokens": 0, "total_tokens": 0}
    if batch_size <= 0:
        raise RuntimeError("embedding_batch_size 必须大于 0。")
    if max_workers <= 0:
        raise RuntimeError("embedding_max_workers 必须大于 0。")

    effective_batch_size = min(batch_size, DEFAULT_EMBEDDING_MAX_BATCH_SIZE)
    headers = resolve_embedding_headers(base_url)
    batches = [
        (start, texts[start : start + effective_batch_size])
        for start in range(0, len(texts), effective_batch_size)
    ]
    embeddings_matrix: np.ndarray | None = None
    usage_totals = {"request_count": 0, "prompt_tokens": 0, "total_tokens": 0}

    def fetch_one_batch(start: int, batch_texts: list[str]) -> tuple[int, np.ndarray, dict[str, int]]:
        payload: dict[str, Any] = {
            "model": model,
            "input": batch_texts,
            "encoding_format": "float",
        }
        if dimensions is not None:
            payload["dimensions"] = dimensions
        response = requests.post(
            base_url,
            headers=headers,
            json=payload,
            timeout=timeout_sec,
        )
        response.raise_for_status()
        data = response.json()
        batch_items = data.get("data", [])
        if len(batch_items) != len(batch_texts):
            raise RuntimeError(f"embedding 返回数量异常: expected={len(batch_texts)} actual={len(batch_items)}")
        batch_items = sorted(batch_items, key=lambda item: item.get("index", 0))
        batch_embeddings = np.asarray(
            [[float(value) for value in item.get("embedding", [])] for item in batch_items],
            dtype=np.float32,
        )
        if batch_embeddings.ndim != 2:
            raise RuntimeError(f"embedding 维度异常: expected=2 actual={batch_embeddings.ndim}")
        if dimensions is not None and batch_embeddings.shape[1] != dimensions:
            raise RuntimeError(
                f"embedding 维度异常: expected={dimensions} actual={[batch_embeddings.shape[1]]}"
            )
        usage_payload = data.get("usage", {})
        usage = {
            "request_count": 1,
            "prompt_tokens": int(usage_payload.get("prompt_tokens", 0) or 0),
            "total_tokens": int(usage_payload.get("total_tokens", 0) or 0),
        }
        return start, batch_embeddings, usage

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(fetch_one_batch, start, batch_texts): start
            for start, batch_texts in batches
        }
        for future in tqdm(as_completed(futures), total=len(futures), desc="embedding_batches"):
            start, batch_embeddings, usage = future.result()
            if embeddings_matrix is None:
                embeddings_matrix = np.empty((len(texts), batch_embeddings.shape[1]), dtype=np.float32)
            elif embeddings_matrix.shape[1] != batch_embeddings.shape[1]:
                raise RuntimeError(
                    f"embedding 维度异常: expected={embeddings_matrix.shape[1]} actual={[batch_embeddings.shape[1]]}"
                )
            end = start + len(batch_embeddings)
            embeddings_matrix[start:end] = batch_embeddings
            usage_totals["request_count"] += usage["request_count"]
            usage_totals["prompt_tokens"] += usage["prompt_tokens"]
            usage_totals["total_tokens"] += usage["total_tokens"]
    if embeddings_matrix is None:
        raise RuntimeError("embedding 结果为空，无法构造矩阵。")
    return embeddings_matrix, usage_totals


def build_neighbors_frame_with_faiss(
    *,
    train_rows: list[dict[str, Any]],
    test_rows: list[dict[str, Any]],
    train_matrix: np.ndarray,
    test_matrix: np.ndarray,
    top_k: int,
    neighbors_num_threads: int,
) -> pd.DataFrame:
    """按 conversation_id 隔离，用 FAISS IndexFlatL2 精确计算组内 neighbors。"""
    if top_k <= 0 or len(test_rows) == 0:
        return pd.DataFrame(columns=["id", "neighbors_id"])
    if neighbors_num_threads <= 0:
        raise RuntimeError("neighbors_num_threads 必须大于 0。")

    try:
        import faiss
    except ImportError as exc:
        raise RuntimeError(
            "当前环境缺少 faiss-cpu，无法执行 FAISS 精确近邻计算。"
        ) from exc

    train_ids = np.asarray([int(row["id"]) for row in train_rows], dtype=np.int64)
    test_ids = np.asarray([int(row["id"]) for row in test_rows], dtype=np.int64)
    train_positions_by_conversation: dict[str, list[int]] = {}
    for row_index, row in enumerate(train_rows):
        train_positions_by_conversation.setdefault(row["conversation_id"], []).append(row_index)

    test_positions_by_conversation: dict[str, list[int]] = {}
    for row_index, row in enumerate(test_rows):
        test_positions_by_conversation.setdefault(row["conversation_id"], []).append(row_index)

    conversation_jobs: list[tuple[str, np.ndarray, np.ndarray]] = []
    for conversation_id in sorted(test_positions_by_conversation):
        train_positions = train_positions_by_conversation.get(conversation_id)
        test_positions = test_positions_by_conversation[conversation_id]
        if not train_positions or not test_positions:
            continue
        conversation_jobs.append(
            (
                conversation_id,
                np.asarray(train_positions, dtype=np.int64),
                np.asarray(test_positions, dtype=np.int64),
            )
        )

    if not conversation_jobs:
        return pd.DataFrame(columns=["id", "neighbors_id"])

    faiss.omp_set_num_threads(1)

    def compute_one_conversation(
        train_positions: np.ndarray,
        test_positions: np.ndarray,
    ) -> list[dict[str, Any]]:
        effective_top_k = min(top_k, len(train_positions))
        if effective_top_k <= 0:
            return []

        local_train_matrix = np.ascontiguousarray(train_matrix[train_positions], dtype=np.float32)
        local_test_matrix = np.ascontiguousarray(test_matrix[test_positions], dtype=np.float32)
        local_train_ids = train_ids[train_positions]
        local_test_ids = test_ids[test_positions]

        index = faiss.IndexFlatL2(local_train_matrix.shape[1])
        index.add(local_train_matrix)
        _distances, indices = index.search(local_test_matrix, effective_top_k)

        records: list[dict[str, Any]] = []
        for row_offset, neighbor_indices in enumerate(indices):
            records.append(
                {
                    "id": int(local_test_ids[row_offset]),
                    "neighbors_id": local_train_ids[neighbor_indices].astype(np.int64),
                }
            )
        return records

    neighbor_records: list[dict[str, Any]] = []
    max_workers = min(neighbors_num_threads, len(conversation_jobs))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(compute_one_conversation, train_positions, test_positions): conversation_id
            for conversation_id, train_positions, test_positions in conversation_jobs
        }
        for future in tqdm(
            as_completed(futures),
            total=len(futures),
            desc="compute_neighbors_by_conversation",
        ):
            neighbor_records.extend(future.result())

    neighbor_records.sort(key=lambda item: item["id"])
    return pd.DataFrame(neighbor_records)


def build_parquet_frames(
    train_rows: list[dict[str, Any]],
    test_rows: list[dict[str, Any]],
    *,
    base_url: str,
    model: str,
    dimensions: int | None,
    batch_size: int,
    max_workers: int,
    timeout_sec: int,
    top_k: int,
    neighbors_num_threads: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """生成 VDBench 风格的 train/test/neighbors/scalar_labels 四张表，并汇总 embedding usage。"""
    train_matrix, train_usage = fetch_embeddings(
        [row["fact_text"] for row in train_rows],
        base_url=base_url,
        model=model,
        dimensions=dimensions,
        batch_size=batch_size,
        max_workers=max_workers,
        timeout_sec=timeout_sec,
    )
    test_matrix, test_usage = fetch_embeddings(
        [row["fact_text"] for row in test_rows],
        base_url=base_url,
        model=model,
        dimensions=dimensions,
        batch_size=batch_size,
        max_workers=max_workers,
        timeout_sec=timeout_sec,
    )

    if train_matrix.ndim != 2 or test_matrix.ndim != 2:
        raise RuntimeError("embedding 维度异常，无法构造 train/test 矩阵。")
    if train_matrix.shape[1] != test_matrix.shape[1]:
        raise RuntimeError("train/test embedding 维度不一致。")

    train_frame = pd.DataFrame(
        {
            "id": [row["id"] for row in train_rows],
            "emb": list(train_matrix),
        }
    )
    test_frame = pd.DataFrame(
        {
            "id": [row["id"] for row in test_rows],
            "emb": list(test_matrix),
        }
    )

    neighbors_frame = build_neighbors_frame_with_faiss(
        train_rows=train_rows,
        test_rows=test_rows,
        train_matrix=train_matrix,
        test_matrix=test_matrix,
        top_k=top_k,
        neighbors_num_threads=neighbors_num_threads,
    )

    scalar_labels_frame = pd.DataFrame(
        {
            "id": [row["id"] for row in train_rows],
            "conversation_id": [row["conversation_id"] for row in train_rows],
            "user_id": [row["user_id"] for row in train_rows],
            "bot_id": [row["bot_id"] for row in train_rows],
        }
    )
    usage_stats = {
        "request_count": train_usage["request_count"] + test_usage["request_count"],
        "prompt_tokens": train_usage["prompt_tokens"] + test_usage["prompt_tokens"],
        "total_tokens": train_usage["total_tokens"] + test_usage["total_tokens"],
    }
    return train_frame, test_frame, neighbors_frame, scalar_labels_frame, usage_stats


def write_sample_neighbors_markdown(
    output_path: Path,
    *,
    train_rows: list[dict[str, Any]],
    test_rows: list[dict[str, Any]],
    neighbors_frame: pd.DataFrame,
    seed: int,
    sample_size: int = DEFAULT_SAMPLE_CASE_COUNT,
    max_neighbors_per_case: int = DEFAULT_SAMPLE_NEIGHBOR_COUNT,
) -> None:
    train_by_id = {int(row["id"]): row for row in train_rows}
    test_by_id = {int(row["id"]): row for row in test_rows}
    neighbor_ids_by_test_id: dict[int, list[int]] = {}
    for record in neighbors_frame.to_dict(orient="records"):
        test_id = int(record["id"])
        neighbor_ids_by_test_id[test_id] = [int(item) for item in record.get("neighbors_id", [])]

    candidate_test_ids = [test_id for test_id in test_by_id if test_id in neighbor_ids_by_test_id]
    if not candidate_test_ids:
        output_path.write_text("# Sample Neighbor Cases\n\nNo sampled neighbor cases available.\n", encoding="utf-8")
        return

    rng = random.Random(seed)
    selected_test_ids = rng.sample(candidate_test_ids, k=min(sample_size, len(candidate_test_ids)))
    lines = ["# Sample Neighbor Cases", ""]
    for sample_index, test_id in enumerate(selected_test_ids, start=1):
        test_row = test_by_id[test_id]
        lines.append(f"## Sample {sample_index}")
        lines.append("")
        lines.append(f"- test_id: `{test_id}`")
        lines.append(f"- conversation_id: `{test_row['conversation_id']}`")
        lines.append(f"- user_id: `{test_row['user_id']}`")
        lines.append(f"- bot_id: `{test_row['bot_id']}`")
        lines.append("")
        lines.append("### Test Memory")
        lines.append("")
        lines.append(test_row["fact_text"])
        lines.append("")
        lines.append("### Neighbor Memories")
        lines.append("")
        for rank, neighbor_id in enumerate(neighbor_ids_by_test_id[test_id][:max_neighbors_per_case], start=1):
            neighbor_row = train_by_id.get(neighbor_id)
            if neighbor_row is None:
                continue
            lines.append(f"{rank}. `{neighbor_id}` | `{neighbor_row['conversation_id']}`")
            lines.append("")
            lines.append(neighbor_row["fact_text"])
            lines.append("")
    output_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def collect_list_length_stats(values: list[Any]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "min": 0,
            "max": 0,
            "avg": 0.0,
            "unique_lengths": [],
        }
    lengths = [len(item) if item is not None else 0 for item in values]
    unique_lengths = sorted(set(lengths))
    return {
        "count": len(lengths),
        "min": min(lengths),
        "max": max(lengths),
        "avg": round(sum(lengths) / len(lengths), 4),
        "unique_lengths": unique_lengths[:20],
    }


def summarize_vdbench_embeddings(table_path: Path) -> dict[str, Any]:
    parquet_file = pq.ParquetFile(table_path)
    sample_vectors: list[Any] = []
    total_to_collect = 8
    for row_group_index in range(parquet_file.num_row_groups):
        batch = parquet_file.read_row_group(row_group_index, columns=["emb"])
        sample_vectors.extend(batch.column("emb").to_pylist()[: total_to_collect - len(sample_vectors)])
        if len(sample_vectors) >= total_to_collect:
            break
    vector_stats = collect_list_length_stats(sample_vectors)
    return {
        "path": table_path.as_posix(),
        "rows": parquet_file.metadata.num_rows,
        "columns": [
            {
                "name": field.name,
                "type": str(field.type),
            }
            for field in parquet_file.schema_arrow
        ],
        "embedding_dim_sample_stats": vector_stats,
    }


def summarize_vdbench_neighbors(table_path: Path) -> dict[str, Any]:
    parquet_file = pq.ParquetFile(table_path)
    table = parquet_file.read(columns=["id", "neighbors_id"])
    neighbor_lists = table.column("neighbors_id").to_pylist()
    length_stats = collect_list_length_stats(neighbor_lists)
    inferred_top_k = None
    if length_stats["count"] > 0 and length_stats["min"] == length_stats["max"]:
        inferred_top_k = length_stats["min"]
    return {
        "path": table_path.as_posix(),
        "rows": parquet_file.metadata.num_rows,
        "columns": [
            {
                "name": field.name,
                "type": str(field.type),
            }
            for field in parquet_file.schema_arrow
        ],
        "neighbors_per_query_stats": length_stats,
        "top_k": inferred_top_k,
        "sample_neighbor_ids": neighbor_lists[:2],
    }


def summarize_vdbench_scalar_labels(table_path: Path) -> dict[str, Any]:
    parquet_file = pq.ParquetFile(table_path)
    table = parquet_file.read(columns=["labels"])
    labels = [str(item or "").strip() for item in table.column("labels").to_pylist()]
    non_empty_count = sum(1 for item in labels if item)
    counter = Counter(labels)
    top_labels = [
        {
            "label": label,
            "count": count,
        }
        for label, count in counter.most_common(20)
    ]
    return {
        "path": table_path.as_posix(),
        "rows": parquet_file.metadata.num_rows,
        "columns": [
            {
                "name": field.name,
                "type": str(field.type),
            }
            for field in parquet_file.schema_arrow
        ],
        "non_empty_count": non_empty_count,
        "unique_label_count": len(counter),
        "top_labels": top_labels,
    }


def build_vdbench_analysis_markdown(
    dataset_dir: Path,
    *,
    train_summary: dict[str, Any],
    test_summary: dict[str, Any],
    neighbors_summary: dict[str, Any],
    scalar_labels_summary: dict[str, Any],
) -> str:
    """把 VDBench 数据集统计整理成一份可直接交流的 markdown 报告。"""
    inferred_50k_meaning = (
        "从 `shuffle_train.parquet` 的行数可推断，`50K` 指的是 base/train 向量库规模为 50000 条。"
    )
    lines = [
        f"# VDBench Dataset Analysis: {dataset_dir.name}",
        "",
        "## 结论摘要",
        "",
        f"- 数据集目录：`{dataset_dir.as_posix()}`",
        f"- `50K` 含义：{inferred_50k_meaning}",
        f"- train/base 向量数：`{train_summary['rows']}`",
        f"- test 查询数：`{test_summary['rows']}`",
        f"- neighbors 标注数：`{neighbors_summary['rows']}`",
        f"- top_k：`{neighbors_summary['top_k']}`",
        f"- 标量属性列：`{', '.join(item['name'] for item in scalar_labels_summary['columns'])}`",
        f"- 标签类别数：`{scalar_labels_summary['unique_label_count']}`",
        "",
        "## 文件结构",
        "",
    ]
    for title, summary in [
        ("shuffle_train.parquet", train_summary),
        ("test.parquet", test_summary),
        ("neighbors.parquet", neighbors_summary),
        ("scalar_labels.parquet", scalar_labels_summary),
    ]:
        lines.append(f"### {title}")
        lines.append("")
        lines.append(f"- 路径：`{summary['path']}`")
        lines.append(f"- 行数：`{summary['rows']}`")
        lines.append("- 字段：")
        for column in summary["columns"]:
            lines.append(f"  - `{column['name']}`: `{column['type']}`")
        if "embedding_dim_sample_stats" in summary:
            stats = summary["embedding_dim_sample_stats"]
            lines.append(
                f"- 向量维度抽样：count=`{stats['count']}` min=`{stats['min']}` max=`{stats['max']}` avg=`{stats['avg']}`"
            )
        if "neighbors_per_query_stats" in summary:
            stats = summary["neighbors_per_query_stats"]
            lines.append(
                f"- 邻居数量统计：count=`{stats['count']}` min=`{stats['min']}` max=`{stats['max']}` avg=`{stats['avg']}`"
            )
        if "unique_label_count" in summary:
            lines.append(f"- 非空标签数：`{summary['non_empty_count']}`")
            lines.append(f"- 唯一标签数：`{summary['unique_label_count']}`")
        lines.append("")
    lines.extend(
        [
            "## 标签分布",
            "",
        ]
    )
    for item in scalar_labels_summary["top_labels"]:
        lines.append(f"- `{item['label']}`: `{item['count']}`")
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


@click.command(name="analyze_vdbench")
@click.option(
    "--dataset-dir",
    default=DEFAULT_VDBENCH_DATASET_DIR,
    show_default=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="待分析的 VDBench 数据集目录。",
)
def analyze_vdbench(dataset_dir: Path) -> None:
    """分析 VDBench 数据集结构，直接输出 50K/top_k/字段与标签分布报告。"""
    train_path = dataset_dir / "shuffle_train.parquet"
    test_path = dataset_dir / "test.parquet"
    neighbors_path = dataset_dir / "neighbors.parquet"
    scalar_labels_path = dataset_dir / "scalar_labels.parquet"
    for required_path in [train_path, test_path, neighbors_path, scalar_labels_path]:
        if not required_path.exists():
            raise click.ClickException(f"缺少必要文件: {required_path}")

    train_summary = summarize_vdbench_embeddings(train_path)
    test_summary = summarize_vdbench_embeddings(test_path)
    neighbors_summary = summarize_vdbench_neighbors(neighbors_path)
    scalar_labels_summary = summarize_vdbench_scalar_labels(scalar_labels_path)

    markdown = build_vdbench_analysis_markdown(
        dataset_dir,
        train_summary=train_summary,
        test_summary=test_summary,
        neighbors_summary=neighbors_summary,
        scalar_labels_summary=scalar_labels_summary,
    )
    click.echo(markdown)


@click.command(name="merge_result")
@click.option(
    "--done-file",
    "done_files",
    multiple=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=[DEFAULT_DONE_FILE_1, DEFAULT_DONE_FILE_2],
    show_default=True,
    help="离线 fact 抽取结果文件，可重复传入。",
)
@click.option(
    "--output-dir",
    default=DEFAULT_MERGE_OUTPUT_DIR,
    show_default=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="合并结果输出目录。",
)
@click.option("--embedding-url", default=DEFAULT_EMBEDDING_BASE_URL, show_default=True, help="embedding 服务地址。")
@click.option("--embedding-model", default=DEFAULT_EMBEDDING_MODEL, show_default=True, help="embedding 模型名。")
@click.option("--embedding-dimensions", default=DEFAULT_EMBEDDING_DIMENSIONS, show_default=True, type=int, help="embedding 向量维度；阿里云 text-embedding-v4 支持 2048/1536/1024/768/512/256/128/64。")
@click.option("--embedding-batch-size", default=DEFAULT_EMBEDDING_MAX_BATCH_SIZE, show_default=True, type=int, help="embedding 单次请求批大小；阿里云兼容接口上限为 10。")
@click.option("--embedding-max-workers", default=DEFAULT_EMBEDDING_MAX_WORKERS, show_default=True, type=int, help="embedding 并发请求数。")
@click.option("--embedding-timeout-sec", default=120, show_default=True, type=int, help="embedding 请求超时秒数。")
@click.option("--embedding-price-per-million-tokens", default=DEFAULT_EMBEDDING_PRICE_PER_MILLION_TOKENS, show_default=True, type=float, help="embedding 输入单价，单位：元/百万 token。")
@click.option("--dedup-thresh", default=DEFAULT_DEDUP_THRESH, show_default=True, type=float, help="conversation 内 fact 去重阈值。")
@click.option("--test-ratio", default=DEFAULT_TEST_RATIO, show_default=True, type=float, help="每个 conversation 的 test fact 比例。")
@click.option("--top-k", default=DEFAULT_TOP_K, show_default=True, type=int, help="neighbors top-k 数量。")
@click.option("--neighbors-num-threads", default=DEFAULT_NEIGHBORS_NUM_THREADS, show_default=True, type=int, help="conversation 级 neighbors 计算并发 worker 数；每个 worker 内使用单线程 FAISS。")
@click.option("--max-size", default=None, type=int, help="最多保留多少个 conversation_id；按去重后首次出现顺序截取。")
@click.option("--seed", default=DEFAULT_SPLIT_SEED, show_default=True, type=int, help="train/test 切分随机种子。")
@click.option("--debug", is_flag=True, help="每个输入文件只读取前 1000 行，走完整真实链路。")
def merge_result(
    done_files: tuple[Path, ...],
    output_dir: Path,
    embedding_url: str,
    embedding_model: str,
    embedding_dimensions: int,
    embedding_batch_size: int,
    embedding_max_workers: int,
    embedding_timeout_sec: int,
    embedding_price_per_million_tokens: float,
    dedup_thresh: float,
    test_ratio: float,
    top_k: int,
    neighbors_num_threads: int,
    max_size: int | None,
    seed: int,
    debug: bool,
) -> None:
    """合并离线 fact 抽取结果，完成去重、切分、向量化与 parquet 数据集落盘。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    parsed_rows, failed_rows = collect_fact_rows(list(done_files), debug=debug)
    if not parsed_rows:
        raise click.ClickException("没有解析出任何有效 facts。")

    deduplicated_rows = deduplicate_conversation_facts(parsed_rows, dist_thresh=dedup_thresh)
    filtered_rows, max_size_stats = filter_rows_by_max_conversations(deduplicated_rows, max_size=max_size)
    if max_size is not None:
        click.echo(f"filtered_conversation_count = {max_size_stats['conversation_count']}")
        click.echo(f"filtered_vector_count = {max_size_stats['vector_count']}")
        click.echo(
            "avg_conversation_vector_ratio = "
            f"{max_size_stats['avg_conversation_vector_ratio'] * 100:.2f}%"
        )
    if not filtered_rows:
        raise click.ClickException("过滤后没有可用 facts。")
    assigned_rows = assign_fact_ids(filtered_rows)
    train_rows, test_rows = split_train_test(assigned_rows, test_ratio=test_ratio, seed=seed)
    if not train_rows:
        raise click.ClickException("train 集为空，无法构造 neighbors。")
    if embedding_batch_size > DEFAULT_EMBEDDING_MAX_BATCH_SIZE and "dashscope.aliyuncs.com" in embedding_url:
        raise click.ClickException("阿里云 embedding 接口单次最多 10 条输入，请将 --embedding-batch-size 调整到 10 及以下。")
    effective_embedding_model, effective_embedding_dimensions = resolve_embedding_runtime_config(
        base_url=embedding_url,
        model=embedding_model,
        dimensions=embedding_dimensions,
        timeout_sec=embedding_timeout_sec,
    )

    train_frame, test_frame, neighbors_frame, scalar_labels_frame, usage_stats = build_parquet_frames(
        train_rows,
        test_rows,
        base_url=embedding_url,
        model=effective_embedding_model,
        dimensions=effective_embedding_dimensions,
        batch_size=embedding_batch_size,
        max_workers=embedding_max_workers,
        timeout_sec=embedding_timeout_sec,
        top_k=top_k,
        neighbors_num_threads=neighbors_num_threads,
    )
    embedding_cost_cny = usage_stats["prompt_tokens"] / 1_000_000 * embedding_price_per_million_tokens

    train_path = output_dir / "shuffle_train.parquet"
    test_path = output_dir / "test.parquet"
    neighbors_path = output_dir / "neighbors.parquet"
    scalar_labels_path = output_dir / "scalar_labels.parquet"
    sample_markdown_path = output_dir / "sample_neighbors.md"
    train_frame.to_parquet(train_path, index=False)
    test_frame.to_parquet(test_path, index=False)
    neighbors_frame.to_parquet(neighbors_path, index=False)
    scalar_labels_frame.to_parquet(scalar_labels_path, index=False)
    write_sample_neighbors_markdown(
        sample_markdown_path,
        train_rows=train_rows,
        test_rows=test_rows,
        neighbors_frame=neighbors_frame,
        seed=seed,
    )

    save2jsonl(parsed_rows, str(output_dir / "parsed_rows.jsonl"))
    save2jsonl(failed_rows, str(output_dir / "failed_rows.jsonl"))
    save2jsonl(assigned_rows, str(output_dir / "all_facts.jsonl"))
    write_json(
        output_dir / "merge_summary.json",
        {
            "done_files": [path.as_posix() for path in done_files],
            "debug": debug,
            "max_size": max_size,
            "filtered_conversation_count": max_size_stats["conversation_count"],
            "filtered_vector_count": max_size_stats["vector_count"],
            "avg_conversation_vector_ratio": max_size_stats["avg_conversation_vector_ratio"],
            "parsed_fact_count": len(parsed_rows),
            "failed_row_count": len(failed_rows),
            "deduplicated_fact_count": len(assigned_rows),
            "train_count": len(train_rows),
            "test_count": len(test_rows),
            "top_k": min(top_k, len(train_rows)),
            "neighbors_num_threads": neighbors_num_threads,
            "seed": seed,
            "dedup_thresh": dedup_thresh,
            "test_ratio": test_ratio,
            "embedding_url": embedding_url,
            "embedding_model": effective_embedding_model,
            "embedding_dimensions": effective_embedding_dimensions,
            "embedding_batch_size": min(embedding_batch_size, DEFAULT_EMBEDDING_MAX_BATCH_SIZE),
            "embedding_max_workers": embedding_max_workers,
            "embedding_price_per_million_tokens": embedding_price_per_million_tokens,
            "embedding_request_count": usage_stats["request_count"],
            "embedding_prompt_tokens": usage_stats["prompt_tokens"],
            "embedding_total_tokens": usage_stats["total_tokens"],
            "embedding_cost_cny": embedding_cost_cny,
            "sample_markdown_file": sample_markdown_path.as_posix(),
        },
    )

    click.echo(f"Build completed: {output_dir}")
    click.echo(f"parsed_fact_count = {len(parsed_rows)}")
    click.echo(f"failed_row_count = {len(failed_rows)}")
    click.echo(f"deduplicated_fact_count = {len(assigned_rows)}")
    click.echo(f"train_count = {len(train_rows)}")
    click.echo(f"test_count = {len(test_rows)}")
    click.echo(f"neighbors_count = {len(neighbors_frame)}")
    click.echo(f"embedding_model = {effective_embedding_model}")
    click.echo(f"embedding_dimensions = {effective_embedding_dimensions}")
    click.echo(f"embedding_request_count = {usage_stats['request_count']}")
    click.echo(f"embedding_prompt_tokens = {usage_stats['prompt_tokens']}")
    click.echo(f"embedding_total_tokens = {usage_stats['total_tokens']}")
    click.echo(f"embedding_cost_cny = {embedding_cost_cny:.6f}")


@click.command(name="merge_result_from_history")
@click.option(
    "--input-file",
    default=DEFAULT_INPUT_FILE,
    show_default=True,
    type=click.Path(exists=True, path_type=Path),
    help="原始 history jsonl 文件，或包含 jsonl 关键词文件名的目录。",
)
@click.option(
    "--output-dir",
    default=DEFAULT_MERGE_HISTORY_OUTPUT_DIR,
    show_default=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="history 合并结果输出目录。",
)
@click.option("--chunk-size", default=DEFAULT_HISTORY_CHUNK_SIZE, show_default=True, type=int, help="每个 embedding 片段包含多少组连续的 user+assistant pair。")
@click.option("--embedding-url", default=DEFAULT_EMBEDDING_BASE_URL, show_default=True, help="embedding 服务地址。")
@click.option("--embedding-model", default=DEFAULT_EMBEDDING_MODEL, show_default=True, help="embedding 模型名。")
@click.option("--embedding-dimensions", default=DEFAULT_EMBEDDING_DIMENSIONS, show_default=True, type=int, help="embedding 向量维度；阿里云 text-embedding-v4 支持 2048/1536/1024/768/512/256/128/64。")
@click.option("--embedding-batch-size", default=DEFAULT_EMBEDDING_MAX_BATCH_SIZE, show_default=True, type=int, help="embedding 单次请求批大小；阿里云兼容接口上限为 10。")
@click.option("--embedding-max-workers", default=DEFAULT_EMBEDDING_MAX_WORKERS, show_default=True, type=int, help="embedding 并发请求数。")
@click.option("--embedding-timeout-sec", default=120, show_default=True, type=int, help="embedding 请求超时秒数。")
@click.option("--embedding-price-per-million-tokens", default=DEFAULT_EMBEDDING_PRICE_PER_MILLION_TOKENS, show_default=True, type=float, help="embedding 输入单价，单位：元/百万 token。")
@click.option("--test-ratio", default=DEFAULT_TEST_RATIO, show_default=True, type=float, help="每个 conversation 的 test chunk 比例。")
@click.option("--top-k", default=DEFAULT_TOP_K, show_default=True, type=int, help="neighbors top-k 数量。")
@click.option("--neighbors-num-threads", default=DEFAULT_NEIGHBORS_NUM_THREADS, show_default=True, type=int, help="conversation 级 neighbors 计算并发 worker 数；每个 worker 内使用单线程 FAISS。")
@click.option("--max-size", default=None, type=int, help="最多处理多少个 conversation；按输入文件顺序截取。")
@click.option("--max-chunk-size", default=None, type=int, help="每个 conversation 最多保留多少个聊天片段 chunk；按 chunk 顺序截取。")
@click.option("--dry-run", is_flag=True, help="只统计当前参数会产出多少向量片段与分布，不请求 embedding。")
@click.option("--seed", default=DEFAULT_SPLIT_SEED, show_default=True, type=int, help="train/test 切分随机种子。")
@click.option("--debug", is_flag=True, help="只读取前 5000 行原始 history，走完整真实链路。")
def merge_result_from_history(
    input_file: Path,
    output_dir: Path,
    chunk_size: int,
    embedding_url: str,
    embedding_model: str,
    embedding_dimensions: int,
    embedding_batch_size: int,
    embedding_max_workers: int,
    embedding_timeout_sec: int,
    embedding_price_per_million_tokens: float,
    test_ratio: float,
    top_k: int,
    neighbors_num_threads: int,
    max_size: int | None,
    max_chunk_size: int | None,
    dry_run: bool,
    seed: int,
    debug: bool,
) -> None:
    """从原始 history 构造聊天片段，完成切分、向量化与 parquet 数据集落盘。"""
    parsed_rows, history_stats = collect_history_chunk_rows(
        input_file,
        chunk_size=chunk_size,
        max_size=max_size,
        max_chunk_size=max_chunk_size,
        debug=debug,
    )
    if not parsed_rows:
        raise click.ClickException("没有从 history 中构造出任何可用聊天片段。")
    if dry_run:
        chunk_stats = history_stats["conversation_chunk_count_stats"]
        click.echo("dry_run = true")
        click.echo(f"conversation_count = {history_stats['conversation_count']}")
        click.echo(f"skipped_conversation_count = {history_stats['skipped_conversation_count']}")
        click.echo(f"vector_count = {history_stats['vector_count']}")
        click.echo(f"chunk_count = {history_stats['chunk_count']}")
        click.echo(f"total_pair_count = {history_stats['total_pair_count']}")
        click.echo(f"conversation_chunk_count_p10 = {chunk_stats['p10']}")
        click.echo(f"conversation_chunk_count_p50 = {chunk_stats['p50']}")
        click.echo(f"conversation_chunk_count_p90 = {chunk_stats['p90']}")
        click.echo(f"conversation_chunk_count_avg = {chunk_stats['avg']}")
        click.echo(f"conversation_chunk_count_min = {chunk_stats['min']}")
        click.echo(f"conversation_chunk_count_max = {chunk_stats['max']}")
        return

    output_dir.mkdir(parents=True, exist_ok=True)

    assigned_rows = assign_fact_ids(parsed_rows)
    train_rows, test_rows = split_train_test(assigned_rows, test_ratio=test_ratio, seed=seed)
    if not train_rows:
        raise click.ClickException("train 集为空，无法构造 neighbors。")
    if embedding_batch_size > DEFAULT_EMBEDDING_MAX_BATCH_SIZE and "dashscope.aliyuncs.com" in embedding_url:
        raise click.ClickException("阿里云 embedding 接口单次最多 10 条输入，请将 --embedding-batch-size 调整到 10 及以下。")
    effective_embedding_model, effective_embedding_dimensions = resolve_embedding_runtime_config(
        base_url=embedding_url,
        model=embedding_model,
        dimensions=embedding_dimensions,
        timeout_sec=embedding_timeout_sec,
    )

    train_frame, test_frame, neighbors_frame, scalar_labels_frame, usage_stats = build_parquet_frames(
        train_rows,
        test_rows,
        base_url=embedding_url,
        model=effective_embedding_model,
        dimensions=effective_embedding_dimensions,
        batch_size=embedding_batch_size,
        max_workers=embedding_max_workers,
        timeout_sec=embedding_timeout_sec,
        top_k=top_k,
        neighbors_num_threads=neighbors_num_threads,
    )
    embedding_cost_cny = usage_stats["prompt_tokens"] / 1_000_000 * embedding_price_per_million_tokens

    train_path = output_dir / "shuffle_train.parquet"
    test_path = output_dir / "test.parquet"
    neighbors_path = output_dir / "neighbors.parquet"
    scalar_labels_path = output_dir / "scalar_labels.parquet"
    sample_markdown_path = output_dir / "sample_neighbors.md"
    train_frame.to_parquet(train_path, index=False)
    test_frame.to_parquet(test_path, index=False)
    neighbors_frame.to_parquet(neighbors_path, index=False)
    scalar_labels_frame.to_parquet(scalar_labels_path, index=False)
    write_sample_neighbors_markdown(
        sample_markdown_path,
        train_rows=train_rows,
        test_rows=test_rows,
        neighbors_frame=neighbors_frame,
        seed=seed,
    )

    save2jsonl(parsed_rows, str(output_dir / "parsed_rows.jsonl"))
    save2jsonl(assigned_rows, str(output_dir / "all_chunks.jsonl"))
    write_json(
        output_dir / "merge_summary.json",
        {
            "input_file": input_file.as_posix(),
            "debug": debug,
            "max_size": max_size,
            "max_chunk_size": max_chunk_size,
            "chunk_size": chunk_size,
            "conversation_count": history_stats["conversation_count"],
            "skipped_conversation_count": history_stats["skipped_conversation_count"],
            "chunk_count": history_stats["chunk_count"],
            "vector_count": history_stats["vector_count"],
            "total_pair_count": history_stats["total_pair_count"],
            "conversation_chunk_count_stats": history_stats["conversation_chunk_count_stats"],
            "assigned_chunk_count": len(assigned_rows),
            "train_count": len(train_rows),
            "test_count": len(test_rows),
            "top_k": min(top_k, len(train_rows)),
            "neighbors_num_threads": neighbors_num_threads,
            "seed": seed,
            "test_ratio": test_ratio,
            "embedding_url": embedding_url,
            "embedding_model": effective_embedding_model,
            "embedding_dimensions": effective_embedding_dimensions,
            "embedding_batch_size": min(embedding_batch_size, DEFAULT_EMBEDDING_MAX_BATCH_SIZE),
            "embedding_max_workers": embedding_max_workers,
            "embedding_price_per_million_tokens": embedding_price_per_million_tokens,
            "embedding_request_count": usage_stats["request_count"],
            "embedding_prompt_tokens": usage_stats["prompt_tokens"],
            "embedding_total_tokens": usage_stats["total_tokens"],
            "embedding_cost_cny": embedding_cost_cny,
            "sample_markdown_file": sample_markdown_path.as_posix(),
        },
    )

    click.echo(f"Build completed: {output_dir}")
    click.echo(f"conversation_count = {history_stats['conversation_count']}")
    click.echo(f"skipped_conversation_count = {history_stats['skipped_conversation_count']}")
    click.echo(f"chunk_count = {history_stats['chunk_count']}")
    click.echo(f"total_pair_count = {history_stats['total_pair_count']}")
    click.echo(f"train_count = {len(train_rows)}")
    click.echo(f"test_count = {len(test_rows)}")
    click.echo(f"neighbors_count = {len(neighbors_frame)}")
    click.echo(f"embedding_model = {effective_embedding_model}")
    click.echo(f"embedding_dimensions = {effective_embedding_dimensions}")
    click.echo(f"embedding_request_count = {usage_stats['request_count']}")
    click.echo(f"embedding_prompt_tokens = {usage_stats['prompt_tokens']}")
    click.echo(f"embedding_total_tokens = {usage_stats['total_tokens']}")
    click.echo(f"embedding_cost_cny = {embedding_cost_cny:.6f}")


cli.add_command(build_tasks)
cli.add_command(merge_result)
cli.add_command(merge_result_from_history)
cli.add_command(analyze_vdbench)


if __name__ == "__main__":
    cli()
