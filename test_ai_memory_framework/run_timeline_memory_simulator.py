from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import click
import requests
from tqdm import tqdm

from src.fact_prompt_lab.runner import normalize_openai_base_url, resolve_openai_credentials
from src.shared_env import load_root_env


DEFAULT_TIMELINE_PROMPT_FILE = Path("/data/shi/online/release/light_memory/prompt/timeline_summary_prompt.txt")
DEFAULT_TIMELINE_BASE_URL = "http://192.168.12.226:7000"
DEFAULT_TIMELINE_MODEL = "gpt-oss-120b-cheap"
DEFAULT_OUTPUT_DIR = Path("outputs/debug")
DEFAULT_TIMEOUT_SEC = 120
DEFAULT_ESTIMATED_PROMPT_PRICE_PER_MILLION_TOKENS = 0.039
DEFAULT_ESTIMATED_COMPLETION_PRICE_PER_MILLION_TOKENS = 0.19


load_root_env()


def resolve_timeline_api_key(base_url: str) -> tuple[str, str]:
    memory_api_key = os.environ.get("MEMORY_LLM_API_KEY", "").strip()
    if memory_api_key:
        return memory_api_key, normalize_openai_base_url(base_url)
    return resolve_openai_credentials(
        base_url_override=base_url,
        allow_empty_api_key=True,
    )


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise click.ClickException(f"JSON 顶层不是对象: {path}")
    return payload


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        payload = json.loads(line)
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps(payload, ensure_ascii=False))
        fp.write("\n")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def safe_slug(value: str, fallback: str) -> str:
    normalized = "".join(ch if ch.isalnum() else "_" for ch in str(value).strip())
    collapsed = "_".join(part for part in normalized.split("_") if part)
    return (collapsed or fallback)[:80]


def build_short_hash(*parts: str) -> str:
    digest = hashlib.md5("::".join(parts).encode("utf-8")).hexdigest()
    return digest[:12]


def normalize_thresholds(values: tuple[int, ...]) -> list[int]:
    normalized = sorted({int(value) for value in values if int(value) > 0})
    if not normalized:
        raise click.ClickException("至少传一个正整数 --fact-threshold-size。")
    return normalized


def normalize_usage(
    usage: dict[str, Any] | None,
) -> dict[str, Any]:
    usage = usage if isinstance(usage, dict) else {}
    prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
    completion_tokens = int(usage.get("completion_tokens", 0) or 0)
    total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)
    estimated_cost = (
        prompt_tokens / 1_000_000 * DEFAULT_ESTIMATED_PROMPT_PRICE_PER_MILLION_TOKENS
        + completion_tokens / 1_000_000 * DEFAULT_ESTIMATED_COMPLETION_PRICE_PER_MILLION_TOKENS
    )
    gateway_cost = usage.get("cost")
    normalized_gateway_cost = float(gateway_cost) if isinstance(gateway_cost, (int, float)) else None
    cost_details = usage.get("cost_details") if isinstance(usage.get("cost_details"), dict) else {}
    upstream_inference_cost = cost_details.get("upstream_inference_cost")
    normalized_upstream_inference_cost = (
        float(upstream_inference_cost) if isinstance(upstream_inference_cost, (int, float)) else None
    )
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost": estimated_cost,
        "gateway_cost": normalized_gateway_cost,
        "upstream_inference_cost": normalized_upstream_inference_cost,
    }


def merge_usage_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "estimated_cost": 0.0,
        "gateway_cost": 0.0,
        "upstream_inference_cost": 0.0,
        "gateway_cost_row_count": 0,
        "upstream_inference_cost_row_count": 0,
        "usage_row_count": 0,
    }
    for row in rows:
        if not bool(row.get("_usage_present")):
            continue
        usage_stats = row.get("_normalized_usage")
        if not isinstance(usage_stats, dict):
            continue
        totals["usage_row_count"] += 1
        totals["prompt_tokens"] += int(usage_stats.get("prompt_tokens", 0) or 0)
        totals["completion_tokens"] += int(usage_stats.get("completion_tokens", 0) or 0)
        totals["total_tokens"] += int(usage_stats.get("total_tokens", 0) or 0)
        totals["estimated_cost"] += float(usage_stats.get("estimated_cost", 0.0) or 0.0)
        gateway_cost = usage_stats.get("gateway_cost")
        if isinstance(gateway_cost, (int, float)):
            totals["gateway_cost"] += float(gateway_cost)
            totals["gateway_cost_row_count"] += 1
        upstream_inference_cost = usage_stats.get("upstream_inference_cost")
        if isinstance(upstream_inference_cost, (int, float)):
            totals["upstream_inference_cost"] += float(upstream_inference_cost)
            totals["upstream_inference_cost_row_count"] += 1
    return totals


def build_fact_records(row: dict[str, Any]) -> list[dict[str, Any]]:
    facts = [str(item).strip() for item in row.get("facts", []) if str(item).strip()]
    write_api_response = row.get("write_api_response")
    new_memories = write_api_response.get("new_memories", []) if isinstance(write_api_response, dict) else []
    fact_records: list[dict[str, Any]] = []
    used_indexes: set[int] = set()
    for fact_index, fact_text in enumerate(facts, start=1):
        matched_memory_id = None
        if fact_index - 1 < len(new_memories):
            item = new_memories[fact_index - 1]
            if isinstance(item, dict) and str(item.get("content", "")).strip() == fact_text:
                matched_memory_id = str(item.get("memory_id", "")).strip() or None
                used_indexes.add(fact_index - 1)
        if matched_memory_id is None:
            for memory_index, item in enumerate(new_memories):
                if memory_index in used_indexes or not isinstance(item, dict):
                    continue
                if str(item.get("content", "")).strip() != fact_text:
                    continue
                matched_memory_id = str(item.get("memory_id", "")).strip() or None
                used_indexes.add(memory_index)
                break
        fact_records.append(
            {
                "round_index": int(row.get("round_index", 0) or 0),
                "fact_index": fact_index,
                "fact_text": fact_text,
                "memory_id": matched_memory_id,
            }
        )
    return fact_records


def build_timeline_prompt_user_content(facts: list[dict[str, Any]]) -> str:
    lines = []
    for item in facts:
        lines.append(f"- {item['fact_text']}")
    return "Facts:\n" + "\n".join(lines)


def extract_message_content(message: Any) -> str:
    if isinstance(message, str):
        return message
    if isinstance(message, list):
        parts: list[str] = []
        for item in message:
            if isinstance(item, dict) and str(item.get("type", "")).strip() == "text":
                text = str(item.get("text", "")).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts)
    return ""


def call_timeline_summary(
    *,
    model_name: str,
    base_url: str,
    prompt_text: str,
    facts: list[dict[str, Any]],
    timeout_sec: int,
) -> tuple[str, dict[str, Any] | None]:
    api_key, normalized_base_url = resolve_timeline_api_key(base_url)
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": prompt_text},
            {"role": "user", "content": build_timeline_prompt_user_content(facts)},
        ],
        "temperature": 0,
    }
    response = requests.post(
        f"{normalized_base_url}/chat/completions",
        json=payload,
        headers=headers,
        timeout=timeout_sec,
    )
    response.raise_for_status()
    data = response.json()
    choices = data.get("choices", [])
    content = ""
    if choices and isinstance(choices[0], dict):
        content = extract_message_content(choices[0].get("message", {}).get("content"))
    summary_text = str(content).strip()
    if not summary_text:
        raise RuntimeError("timeline summary 返回为空。")
    usage = data.get("usage")
    return summary_text, usage if isinstance(usage, dict) else None


def build_source_context(
    *,
    summary_file: Path | None,
    results_file: Path | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if summary_file is None and results_file is None:
        raise click.ClickException("--summary-file 和 --results-file 至少传一个。")

    source_summary: dict[str, Any] = {}
    if summary_file is not None:
        source_summary = load_json(summary_file)
        results_path = Path(str(source_summary.get("results_file", "")).strip())
        if not results_path.exists():
            raise click.ClickException(f"summary_file 指向的 results_file 不存在: {results_path}")
    else:
        assert results_file is not None
        results_path = results_file

    source_rows = load_jsonl(results_path)
    if not source_rows:
        raise click.ClickException(f"results_file 中没有可用结果: {results_path}")

    first_row = source_rows[0]
    source_context = {
        "summary_file": summary_file.as_posix() if summary_file is not None else "",
        "results_file": results_path.as_posix(),
        "source_run_token": str(source_summary.get("run_token", "")).strip() or str(first_row.get("run_token", "")).strip(),
        "source_fact_prompt_name": str(source_summary.get("fact_prompt_name", "")).strip() or str(first_row.get("fact_prompt_name", "")).strip(),
        "source_update_prompt_name": str(source_summary.get("update_prompt_name", "")).strip() or str(first_row.get("update_prompt_name", "")).strip(),
        "source_model_name": str(source_summary.get("model_name", "")).strip() or str(first_row.get("model_name", "")).strip(),
        "source_input_file": str(source_summary.get("input_file", "")).strip(),
        "source_data_source": str(source_summary.get("data_source", "")).strip(),
    }
    return source_context, source_rows


def filter_source_rows(
    rows: list[dict[str, Any]],
    *,
    conversation_ids: tuple[str, ...],
    max_size: int | None,
) -> list[dict[str, Any]]:
    selected_conversation_ids = {item.strip() for item in conversation_ids if item.strip()}
    filtered_rows = []
    for row in rows:
        conversation_id = str(row.get("conversation_id", "")).strip()
        if selected_conversation_ids and conversation_id not in selected_conversation_ids:
            continue
        normalized_usage = normalize_usage(row.get("usage") if isinstance(row.get("usage"), dict) else None)
        cloned = dict(row)
        cloned["_usage_present"] = isinstance(row.get("usage"), dict)
        cloned["_normalized_usage"] = normalized_usage
        filtered_rows.append(cloned)

    if max_size is not None and max_size > 0:
        keep_ids = sorted({str(row.get("conversation_id", "")).strip() for row in filtered_rows if str(row.get("conversation_id", "")).strip()})[:max_size]
        keep_id_set = set(keep_ids)
        filtered_rows = [row for row in filtered_rows if str(row.get("conversation_id", "")).strip() in keep_id_set]
    return filtered_rows


def build_conversation_groups(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        conversation_id = str(row.get("conversation_id", "")).strip()
        if not conversation_id:
            continue
        grouped[conversation_id].append(row)
    for conversation_id in list(grouped):
        grouped[conversation_id] = sorted(grouped[conversation_id], key=lambda item: int(item.get("round_index", 0) or 0))
    return dict(grouped)


def schedule_timeline_events(
    conversation_rows: dict[str, list[dict[str, Any]]],
    *,
    thresholds: list[int],
    flush_tail: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    scheduled_events: list[dict[str, Any]] = []
    conversation_stats: list[dict[str, Any]] = []
    for threshold in thresholds:
        for conversation_id in sorted(conversation_rows):
            rows = conversation_rows[conversation_id]
            case_id = str(rows[0].get("case_id", "")).strip() if rows else ""
            pending_facts: list[dict[str, Any]] = []
            planned_events: list[dict[str, Any]] = []
            total_fact_count = 0
            for row in rows:
                fact_records = build_fact_records(row)
                total_fact_count += len(fact_records)
                pending_facts.extend(fact_records)
                while len(pending_facts) >= threshold:
                    consumed_facts = pending_facts[:threshold]
                    pending_facts = pending_facts[threshold:]
                    planned_events.append(
                        {
                            "conversation_id": conversation_id,
                            "case_id": case_id,
                            "threshold": threshold,
                            "facts": consumed_facts,
                            "trigger_round_index": consumed_facts[-1]["round_index"],
                            "is_tail_flush": False,
                        }
                    )
            if flush_tail and pending_facts:
                planned_events.append(
                    {
                        "conversation_id": conversation_id,
                        "case_id": case_id,
                        "threshold": threshold,
                        "facts": list(pending_facts),
                        "trigger_round_index": pending_facts[-1]["round_index"],
                        "is_tail_flush": True,
                    }
                )
                pending_facts = []

            base_usage = merge_usage_stats(rows)
            for timeline_index, event in enumerate(planned_events, start=1):
                consumed_facts = event["facts"]
                source_round_indices = sorted({int(item["round_index"]) for item in consumed_facts})
                scheduled_events.append(
                    {
                        "conversation_id": conversation_id,
                        "case_id": case_id,
                        "threshold": threshold,
                        "timeline_index": timeline_index,
                        "facts": consumed_facts,
                        "fact_count": len(consumed_facts),
                        "trigger_round_index": int(event["trigger_round_index"]),
                        "source_round_indices": source_round_indices,
                        "source_round_start": source_round_indices[0],
                        "source_round_end": source_round_indices[-1],
                        "is_tail_flush": bool(event["is_tail_flush"]),
                    }
                )
            conversation_stats.append(
                {
                    "conversation_id": conversation_id,
                    "case_id": case_id,
                    "threshold": threshold,
                    "round_count": len(rows),
                    "total_fact_count": total_fact_count,
                    "scheduled_timeline_call_count": len(planned_events),
                    "scheduled_consumed_fact_count": sum(len(event["facts"]) for event in planned_events),
                    "leftover_fact_count": len(pending_facts),
                    "base_prompt_tokens": base_usage["prompt_tokens"],
                    "base_completion_tokens": base_usage["completion_tokens"],
                    "base_total_tokens": base_usage["total_tokens"],
                    "base_estimated_cost": base_usage["estimated_cost"],
                    "base_gateway_cost": base_usage["gateway_cost"],
                    "base_upstream_inference_cost": base_usage["upstream_inference_cost"],
                }
            )
    scheduled_events.sort(key=lambda item: (item["threshold"], item["conversation_id"], item["timeline_index"]))
    return scheduled_events, conversation_stats


def build_output_paths(
    *,
    output_dir: Path,
    source_run_token: str,
    thresholds: list[int],
    timeline_model_name: str,
    flush_tail: bool,
) -> tuple[str, Path, Path]:
    threshold_slug = "-".join(str(item) for item in thresholds)
    config_hash = build_short_hash(
        source_run_token,
        threshold_slug,
        timeline_model_name,
        "flush_tail" if flush_tail else "no_flush_tail",
    )
    source_slug = safe_slug(source_run_token, "source_run")
    run_token = f"timeline_memory_simulator__{source_slug}__t_{threshold_slug}__{config_hash}"
    detail_file = output_dir / f"{run_token}__details.jsonl"
    summary_file = output_dir / f"{run_token}__summary.json"
    return run_token, detail_file, summary_file


def finalize_conversation_stats(
    base_stats: list[dict[str, Any]],
    detail_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    timeline_stats_map: dict[tuple[str, int], dict[str, Any]] = {}
    for row in detail_rows:
        key = (str(row.get("conversation_id", "")).strip(), int(row.get("threshold", 0) or 0))
        bucket = timeline_stats_map.setdefault(
            key,
            {
                "timeline_call_count": 0,
                "success_timeline_call_count": 0,
                "error_count": 0,
                "timeline_prompt_tokens": 0,
                "timeline_completion_tokens": 0,
                "timeline_total_tokens": 0,
                "timeline_estimated_cost": 0.0,
                "timeline_gateway_cost": 0.0,
                "timeline_upstream_inference_cost": 0.0,
                "timeline_gateway_cost_row_count": 0,
                "timeline_upstream_inference_cost_row_count": 0,
            },
        )
        bucket["timeline_call_count"] += 1
        if str(row.get("error", "")).strip():
            bucket["error_count"] += 1
            continue
        bucket["success_timeline_call_count"] += 1
        usage_stats = row.get("timeline_usage_stats") if isinstance(row.get("timeline_usage_stats"), dict) else {}
        bucket["timeline_prompt_tokens"] += int(usage_stats.get("prompt_tokens", 0) or 0)
        bucket["timeline_completion_tokens"] += int(usage_stats.get("completion_tokens", 0) or 0)
        bucket["timeline_total_tokens"] += int(usage_stats.get("total_tokens", 0) or 0)
        bucket["timeline_estimated_cost"] += float(usage_stats.get("estimated_cost", 0.0) or 0.0)
        gateway_cost = usage_stats.get("gateway_cost")
        if isinstance(gateway_cost, (int, float)):
            bucket["timeline_gateway_cost"] += float(gateway_cost)
            bucket["timeline_gateway_cost_row_count"] += 1
        upstream_inference_cost = usage_stats.get("upstream_inference_cost")
        if isinstance(upstream_inference_cost, (int, float)):
            bucket["timeline_upstream_inference_cost"] += float(upstream_inference_cost)
            bucket["timeline_upstream_inference_cost_row_count"] += 1

    finalized: list[dict[str, Any]] = []
    for row in base_stats:
        key = (str(row.get("conversation_id", "")).strip(), int(row.get("threshold", 0) or 0))
        timeline_stats = timeline_stats_map.get(
            key,
            {
                "timeline_call_count": 0,
                "success_timeline_call_count": 0,
                "error_count": 0,
                "timeline_prompt_tokens": 0,
                "timeline_completion_tokens": 0,
                "timeline_total_tokens": 0,
                "timeline_estimated_cost": 0.0,
                "timeline_gateway_cost": 0.0,
                "timeline_upstream_inference_cost": 0.0,
                "timeline_gateway_cost_row_count": 0,
                "timeline_upstream_inference_cost_row_count": 0,
            },
        )
        finalized.append(
            {
                **row,
                **timeline_stats,
                "combined_prompt_tokens": int(row["base_prompt_tokens"]) + int(timeline_stats["timeline_prompt_tokens"]),
                "combined_completion_tokens": int(row["base_completion_tokens"]) + int(timeline_stats["timeline_completion_tokens"]),
                "combined_total_tokens": int(row["base_total_tokens"]) + int(timeline_stats["timeline_total_tokens"]),
                "combined_estimated_cost": float(row["base_estimated_cost"]) + float(timeline_stats["timeline_estimated_cost"]),
                "combined_gateway_cost": float(row["base_gateway_cost"]) + float(timeline_stats["timeline_gateway_cost"]),
                "combined_upstream_inference_cost": float(row["base_upstream_inference_cost"]) + float(timeline_stats["timeline_upstream_inference_cost"]),
            }
        )
    finalized.sort(key=lambda item: (int(item["threshold"]), str(item["conversation_id"])))
    return finalized


def build_threshold_stats(
    *,
    thresholds: list[int],
    conversation_stats: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for threshold in thresholds:
        bucket_rows = [row for row in conversation_stats if int(row.get("threshold", 0) or 0) == threshold]
        rows.append(
            {
                "threshold": threshold,
                "conversation_count": len(bucket_rows),
                "scheduled_timeline_call_count": sum(int(row.get("scheduled_timeline_call_count", 0) or 0) for row in bucket_rows),
                "success_timeline_call_count": sum(int(row.get("success_timeline_call_count", 0) or 0) for row in bucket_rows),
                "error_count": sum(int(row.get("error_count", 0) or 0) for row in bucket_rows),
                "scheduled_consumed_fact_count": sum(int(row.get("scheduled_consumed_fact_count", 0) or 0) for row in bucket_rows),
                "leftover_fact_count": sum(int(row.get("leftover_fact_count", 0) or 0) for row in bucket_rows),
                "base_prompt_tokens": sum(int(row.get("base_prompt_tokens", 0) or 0) for row in bucket_rows),
                "base_completion_tokens": sum(int(row.get("base_completion_tokens", 0) or 0) for row in bucket_rows),
                "base_total_tokens": sum(int(row.get("base_total_tokens", 0) or 0) for row in bucket_rows),
                "base_estimated_cost": sum(float(row.get("base_estimated_cost", 0.0) or 0.0) for row in bucket_rows),
                "base_gateway_cost": sum(float(row.get("base_gateway_cost", 0.0) or 0.0) for row in bucket_rows),
                "base_upstream_inference_cost": sum(float(row.get("base_upstream_inference_cost", 0.0) or 0.0) for row in bucket_rows),
                "timeline_prompt_tokens": sum(int(row.get("timeline_prompt_tokens", 0) or 0) for row in bucket_rows),
                "timeline_completion_tokens": sum(int(row.get("timeline_completion_tokens", 0) or 0) for row in bucket_rows),
                "timeline_total_tokens": sum(int(row.get("timeline_total_tokens", 0) or 0) for row in bucket_rows),
                "timeline_estimated_cost": sum(float(row.get("timeline_estimated_cost", 0.0) or 0.0) for row in bucket_rows),
                "timeline_gateway_cost": sum(float(row.get("timeline_gateway_cost", 0.0) or 0.0) for row in bucket_rows),
                "timeline_upstream_inference_cost": sum(float(row.get("timeline_upstream_inference_cost", 0.0) or 0.0) for row in bucket_rows),
                "combined_prompt_tokens": sum(int(row.get("combined_prompt_tokens", 0) or 0) for row in bucket_rows),
                "combined_completion_tokens": sum(int(row.get("combined_completion_tokens", 0) or 0) for row in bucket_rows),
                "combined_total_tokens": sum(int(row.get("combined_total_tokens", 0) or 0) for row in bucket_rows),
                "combined_estimated_cost": sum(float(row.get("combined_estimated_cost", 0.0) or 0.0) for row in bucket_rows),
                "combined_gateway_cost": sum(float(row.get("combined_gateway_cost", 0.0) or 0.0) for row in bucket_rows),
                "combined_upstream_inference_cost": sum(float(row.get("combined_upstream_inference_cost", 0.0) or 0.0) for row in bucket_rows),
            }
        )
    return rows


@click.group()
def cli() -> None:
    return None


@cli.command("run")
@click.option("--summary-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="run_memory_simulator_v2 产出的 run summary json。")
@click.option("--results-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="run_memory_simulator_v2 产出的 results jsonl。")
@click.option(
    "--timeline-prompt-file",
    default=DEFAULT_TIMELINE_PROMPT_FILE,
    show_default=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="timeline summary prompt 文件。",
)
@click.option("--timeline-model-name", default=DEFAULT_TIMELINE_MODEL, show_default=True, help="timeline summary 使用的模型名。")
@click.option("--timeline-base-url", default=DEFAULT_TIMELINE_BASE_URL, show_default=True, help="OpenAI 兼容网关地址。")
@click.option("--fact-threshold-size", "fact_threshold_sizes", multiple=True, type=int, required=True, help="达到多少条 fact 后触发一次 timeline summary，可重复传入。")
@click.option("--flush-tail/--no-flush-tail", default=False, show_default=True, help="会话结束时是否把未达阈值的尾部 fact 也补生成一条 timeline。")
@click.option("--force", is_flag=True, help="即使目标输出已存在，也强制覆盖重跑。")
@click.option("--conversation-id", "conversation_ids", multiple=True, help="只跑指定 conversation，可重复传入。")
@click.option("--max-size", type=int, default=None, help="限制本次处理的 conversation 数，按 conversation_id 排序后截断。")
@click.option("--max-workers", type=int, default=16, show_default=True, help="timeline summary 并发请求数。")
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--timeout-sec", default=DEFAULT_TIMEOUT_SEC, show_default=True, type=int, help="单次 timeline summary 请求超时秒数。")
def run(
    summary_file: Path | None,
    results_file: Path | None,
    timeline_prompt_file: Path,
    timeline_model_name: str,
    timeline_base_url: str,
    fact_threshold_sizes: tuple[int, ...],
    flush_tail: bool,
    force: bool,
    conversation_ids: tuple[str, ...],
    max_size: int | None,
    max_workers: int,
    output_dir: Path,
    timeout_sec: int,
) -> None:
    thresholds = normalize_thresholds(fact_threshold_sizes)
    source_context, source_rows = build_source_context(summary_file=summary_file, results_file=results_file)
    filtered_rows = filter_source_rows(
        source_rows,
        conversation_ids=conversation_ids,
        max_size=max_size,
    )
    if not filtered_rows:
        raise click.ClickException("筛选后没有可用结果。")

    conversation_rows = build_conversation_groups(filtered_rows)
    if not conversation_rows:
        raise click.ClickException("没有可用的 conversation 结果。")

    run_token, detail_file, output_summary_file = build_output_paths(
        output_dir=output_dir,
        source_run_token=source_context["source_run_token"] or Path(source_context["results_file"]).stem,
        thresholds=thresholds,
        timeline_model_name=timeline_model_name,
        flush_tail=flush_tail,
    )
    if not force and detail_file.exists() and output_summary_file.exists():
        click.echo(f"skip_existing = true")
        click.echo(f"summary_file = {output_summary_file.as_posix()}")
        click.echo(f"detail_file = {detail_file.as_posix()}")
        click.echo("如果要覆盖重跑，请显式传 --force")
        return
    if detail_file.exists():
        detail_file.unlink()

    timeline_prompt_text = timeline_prompt_file.read_text(encoding="utf-8").strip()
    normalized_timeline_base_url = normalize_openai_base_url(timeline_base_url)
    scheduled_events, base_conversation_stats = schedule_timeline_events(
        conversation_rows,
        thresholds=thresholds,
        flush_tail=flush_tail,
    )

    def run_one_event(event: dict[str, Any]) -> dict[str, Any]:
        summary_text = ""
        raw_usage = None
        error = ""
        try:
            summary_text, raw_usage = call_timeline_summary(
                model_name=timeline_model_name,
                base_url=normalized_timeline_base_url,
                prompt_text=timeline_prompt_text,
                facts=event["facts"],
                timeout_sec=timeout_sec,
            )
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
        usage_stats = normalize_usage(raw_usage)
        return {
            "run_token": run_token,
            "source_run_token": source_context["source_run_token"],
            "source_results_file": source_context["results_file"],
            "source_summary_file": source_context["summary_file"],
            "source_fact_prompt_name": source_context["source_fact_prompt_name"],
            "source_update_prompt_name": source_context["source_update_prompt_name"],
            "source_model_name": source_context["source_model_name"],
            "timeline_model_name": timeline_model_name,
            "timeline_base_url": normalized_timeline_base_url,
            "timeline_prompt_file": timeline_prompt_file.as_posix(),
            "conversation_id": event["conversation_id"],
            "case_id": event["case_id"],
            "threshold": event["threshold"],
            "timeline_index": event["timeline_index"],
            "trigger_round_index": event["trigger_round_index"],
            "source_round_start": event["source_round_start"],
            "source_round_end": event["source_round_end"],
            "source_round_indices": event["source_round_indices"],
            "fact_count": event["fact_count"],
            "facts": event["facts"],
            "is_tail_flush": event["is_tail_flush"],
            "summary_text": summary_text,
            "timeline_usage": raw_usage if isinstance(raw_usage, dict) else None,
            "timeline_usage_stats": usage_stats,
            "error": error,
        }

    detail_rows: list[dict[str, Any]] = []
    progress = tqdm(total=len(scheduled_events), desc=f"timeline | {timeline_model_name}", unit="call", leave=True)
    try:
        max_workers = max(1, min(max_workers, len(scheduled_events) or 1))
        if max_workers == 1:
            for event in scheduled_events:
                detail_row = run_one_event(event)
                append_jsonl(detail_file, detail_row)
                detail_rows.append(detail_row)
                progress.update(1)
        else:
            ordered_detail_rows: list[dict[str, Any] | None] = [None] * len(scheduled_events)
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {
                    executor.submit(run_one_event, event): event_index
                    for event_index, event in enumerate(scheduled_events)
                }
                for future in as_completed(future_map):
                    ordered_detail_rows[future_map[future]] = future.result()
                    progress.update(1)
            for detail_row in ordered_detail_rows:
                assert detail_row is not None
                append_jsonl(detail_file, detail_row)
                detail_rows.append(detail_row)
    finally:
        progress.close()

    finalized_conversation_stats = finalize_conversation_stats(base_conversation_stats, detail_rows)
    threshold_stats = build_threshold_stats(thresholds=thresholds, conversation_stats=finalized_conversation_stats)
    base_usage = merge_usage_stats(filtered_rows)
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_token": run_token,
        "source_run_token": source_context["source_run_token"],
        "source_summary_file": source_context["summary_file"],
        "source_results_file": source_context["results_file"],
        "source_input_file": source_context["source_input_file"],
        "source_data_source": source_context["source_data_source"],
        "source_fact_prompt_name": source_context["source_fact_prompt_name"],
        "source_update_prompt_name": source_context["source_update_prompt_name"],
        "source_model_name": source_context["source_model_name"],
        "timeline_prompt_file": timeline_prompt_file.as_posix(),
        "timeline_model_name": timeline_model_name,
        "timeline_base_url": normalized_timeline_base_url,
        "estimated_prompt_price_per_million_tokens": DEFAULT_ESTIMATED_PROMPT_PRICE_PER_MILLION_TOKENS,
        "estimated_completion_price_per_million_tokens": DEFAULT_ESTIMATED_COMPLETION_PRICE_PER_MILLION_TOKENS,
        "flush_tail": flush_tail,
        "thresholds": thresholds,
        "conversation_count": len(conversation_rows),
        "scheduled_timeline_call_count": len(scheduled_events),
        "detail_file": detail_file.as_posix(),
        "base_usage": base_usage,
        "threshold_stats": threshold_stats,
        "conversation_stats": finalized_conversation_stats,
    }
    write_json(output_summary_file, summary)

    click.echo(f"summary_file = {output_summary_file.as_posix()}")
    click.echo(f"detail_file = {detail_file.as_posix()}")
    click.echo(f"conversation_count = {len(conversation_rows)}")
    click.echo(f"scheduled_timeline_call_count = {len(scheduled_events)}")
    for row in threshold_stats:
        click.echo(
            " | ".join(
                [
                    f"threshold={row['threshold']}",
                    f"timeline_calls={row['scheduled_timeline_call_count']}",
                    f"errors={row['error_count']}",
                    f"timeline_total_tokens={row['timeline_total_tokens']}",
                    f"combined_total_tokens={row['combined_total_tokens']}",
                    f"combined_estimated_cost={row['combined_estimated_cost']:.6f}",
                    f"combined_gateway_cost={row['combined_gateway_cost']:.6f}",
                    f"combined_upstream_inference_cost={row['combined_upstream_inference_cost']:.6f}",
                ]
            )
        )


if __name__ == "__main__":
    cli()
