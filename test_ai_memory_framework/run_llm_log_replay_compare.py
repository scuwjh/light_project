from __future__ import annotations

import hashlib
import json
import os
import random
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import click
import requests
from tqdm import tqdm

from src.fact_prompt_lab.runner import normalize_openai_base_url, resolve_openai_credentials
from src.shared_env import load_root_env


DEFAULT_LLM_LOG_FILE = Path("/data/shi/online/release/light_memory/logs/prompt_debug_svr.jsonl")
DEFAULT_OUTPUT_DIR = Path("outputs/debug")
DEFAULT_BASE_URL = "http://192.168.12.226:7000"
DEFAULT_MODEL_NAME = "gpt-oss-120b-cheap"
DEFAULT_TIMEOUT_SEC = 120


load_root_env()


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise click.ClickException(f"JSON 顶层不是对象: {path}")
    return payload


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


def resolve_replay_api_key(base_url: str) -> tuple[str, str]:
    memory_api_key = os.environ.get("MEMORY_LLM_API_KEY", "").strip()
    if memory_api_key:
        return memory_api_key, normalize_openai_base_url(base_url)
    return resolve_openai_credentials(
        base_url_override=base_url,
        allow_empty_api_key=True,
    )


def read_last_jsonl_rows(path: Path, tail_size: int) -> list[dict[str, Any]]:
    rows: deque[dict[str, Any]] = deque(maxlen=tail_size)
    with path.open("r", encoding="utf-8") as fp:
        for raw_line in fp:
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
    return list(rows)


def normalize_request_messages(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip()
        content = item.get("content")
        if not role or content in (None, ""):
            continue
        rows.append(dict(item))
    return rows


def sanitize_request_params(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    allowed_keys = {
        "temperature",
        "top_p",
        "max_tokens",
        "max_completion_tokens",
        "response_format",
        "stop",
        "frequency_penalty",
        "presence_penalty",
        "tools",
        "tool_choice",
        "parallel_tool_calls",
        "reasoning_effort",
    }
    sanitized: dict[str, Any] = {}
    for key in allowed_keys:
        raw_value = value.get(key)
        if raw_value in (None, "", "***REDACTED***"):
            continue
        if key in {"max_tokens", "max_completion_tokens"}:
            if isinstance(raw_value, bool):
                continue
            if isinstance(raw_value, (int, float)):
                sanitized[key] = int(raw_value)
            else:
                normalized = str(raw_value).strip()
                if normalized.isdigit():
                    sanitized[key] = int(normalized)
            continue
        sanitized[key] = raw_value
    return sanitized


def extract_response_text(row: dict[str, Any]) -> str:
    response = row.get("response")
    if not isinstance(response, dict):
        return ""
    parsed = response.get("parsed")
    if isinstance(parsed, str) and parsed.strip():
        return parsed
    content = response.get("content")
    if isinstance(content, str) and content.strip():
        return content
    raw_payload = response.get("raw")
    if isinstance(raw_payload, dict):
        choices = raw_payload.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict):
                message_content = message.get("content")
                if isinstance(message_content, str) and message_content.strip():
                    return message_content
    return ""


def extract_usage(row: dict[str, Any]) -> dict[str, Any] | None:
    response = row.get("response")
    if not isinstance(response, dict):
        return None
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return None
    return dict(usage)


def normalize_usage(usage: dict[str, Any] | None) -> dict[str, Any]:
    usage = usage if isinstance(usage, dict) else {}
    prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
    completion_tokens = int(usage.get("completion_tokens", 0) or 0)
    total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)
    prompt_details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    cached_tokens = int(prompt_details.get("cached_tokens", 0) or 0)
    cache_write_tokens = int(prompt_details.get("cache_write_tokens", 0) or 0)
    prompt_ratio = prompt_tokens / total_tokens if total_tokens else 0.0
    completion_ratio = completion_tokens / total_tokens if total_tokens else 0.0
    cached_ratio = cached_tokens / prompt_tokens if prompt_tokens else 0.0
    cache_write_ratio = cache_write_tokens / prompt_tokens if prompt_tokens else 0.0
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cached_tokens": cached_tokens,
        "cache_write_tokens": cache_write_tokens,
        "prompt_ratio": prompt_ratio,
        "completion_ratio": completion_ratio,
        "cached_ratio": cached_ratio,
        "cache_write_ratio": cache_write_ratio,
        "cost": usage.get("cost"),
    }


def aggregate_usage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {
        "sample_count": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cached_tokens": 0,
        "cache_write_tokens": 0,
        "avg_prompt_ratio": 0.0,
        "avg_completion_ratio": 0.0,
        "avg_cached_ratio": 0.0,
        "avg_cache_write_ratio": 0.0,
    }
    if not rows:
        return totals
    for row in rows:
        totals["sample_count"] += 1
        totals["prompt_tokens"] += int(row.get("prompt_tokens", 0) or 0)
        totals["completion_tokens"] += int(row.get("completion_tokens", 0) or 0)
        totals["total_tokens"] += int(row.get("total_tokens", 0) or 0)
        totals["cached_tokens"] += int(row.get("cached_tokens", 0) or 0)
        totals["cache_write_tokens"] += int(row.get("cache_write_tokens", 0) or 0)
        totals["avg_prompt_ratio"] += float(row.get("prompt_ratio", 0.0) or 0.0)
        totals["avg_completion_ratio"] += float(row.get("completion_ratio", 0.0) or 0.0)
        totals["avg_cached_ratio"] += float(row.get("cached_ratio", 0.0) or 0.0)
        totals["avg_cache_write_ratio"] += float(row.get("cache_write_ratio", 0.0) or 0.0)
    sample_count = totals["sample_count"]
    totals["avg_prompt_ratio"] /= sample_count
    totals["avg_completion_ratio"] /= sample_count
    totals["avg_cached_ratio"] /= sample_count
    totals["avg_cache_write_ratio"] /= sample_count
    return totals


def has_error(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def build_request_payload(messages: list[dict[str, Any]], params: dict[str, Any], model_name: str) -> dict[str, Any]:
    payload = {
        "model": model_name,
        "messages": messages,
    }
    payload.update(params)
    payload["model"] = model_name
    return payload


def call_openai_compatible(
    *,
    base_url: str,
    model_name: str,
    messages: list[dict[str, Any]],
    params: dict[str, Any],
    timeout_sec: int,
) -> tuple[str, dict[str, Any] | None, dict[str, Any]]:
    api_key, normalized_base_url = resolve_replay_api_key(base_url)
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = build_request_payload(messages, params, model_name)
    started_at = time.time()
    response = requests.post(
        f"{normalized_base_url}/chat/completions",
        headers=headers,
        json=payload,
        timeout=timeout_sec,
    )
    latency_ms = (time.time() - started_at) * 1000
    response.raise_for_status()
    data = response.json()
    choices = data.get("choices") if isinstance(data, dict) else None
    content = ""
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        message = choices[0].get("message")
        if isinstance(message, dict):
            raw_content = message.get("content")
            if isinstance(raw_content, str):
                content = raw_content
            elif isinstance(raw_content, list):
                content = "\n".join(
                    str(item.get("text", "")).strip()
                    for item in raw_content
                    if isinstance(item, dict) and str(item.get("type", "")).strip() == "text"
                ).strip()
    usage = data.get("usage") if isinstance(data, dict) and isinstance(data.get("usage"), dict) else None
    return content, usage, {"latency_ms": latency_ms, "raw_response": data, "request_payload": payload}


def select_candidate_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        request = row.get("request") if isinstance(row.get("request"), dict) else {}
        messages = normalize_request_messages(request.get("messages"))
        if not messages:
            continue
        response_text = extract_response_text(row)
        candidates.append(
            {
                "_tail_index": index,
                "_messages": messages,
                "_params": sanitize_request_params(request.get("params")),
                "_old_response_text": response_text,
                "_old_usage": extract_usage(row),
                "_row": row,
            }
        )
    return candidates


def choose_samples(candidates: list[dict[str, Any]], sample_size: int, seed: int | None) -> list[dict[str, Any]]:
    if sample_size <= 0:
        raise click.ClickException("--sample-size 必须大于 0。")
    if not candidates:
        return []
    target_size = min(sample_size, len(candidates))
    if target_size == len(candidates):
        return list(candidates)
    indexes = sorted(random.Random(seed).sample(range(len(candidates)), k=target_size))
    return [candidates[index] for index in indexes]


@click.group()
def cli() -> None:
    return None


@cli.command("run")
@click.option("--llm-log-file", default=DEFAULT_LLM_LOG_FILE, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--tail-size", type=int, required=True, help="只在 llm_log 末尾 N 行里抽样。")
@click.option("--sample-size", type=int, required=True, help="从末尾 N 行候选里随机抽 K 条。")
@click.option("--seed", type=int, default=None, help="随机抽样种子。")
@click.option("--model-name", default=DEFAULT_MODEL_NAME, show_default=True, help="新模型名。")
@click.option("--base-url", default=DEFAULT_BASE_URL, show_default=True, help="OpenAI 兼容网关地址。")
@click.option("--max-workers", default=16, show_default=True, type=int, help="并发 replay 请求数。")
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--timeout-sec", default=DEFAULT_TIMEOUT_SEC, show_default=True, type=int)
def run(
    llm_log_file: Path,
    tail_size: int,
    sample_size: int,
    seed: int | None,
    model_name: str,
    base_url: str,
    max_workers: int,
    output_dir: Path,
    timeout_sec: int,
) -> None:
    if tail_size <= 0:
        raise click.ClickException("--tail-size 必须大于 0。")
    if sample_size <= 0:
        raise click.ClickException("--sample-size 必须大于 0。")
    if max_workers <= 0:
        raise click.ClickException("--max-workers 必须大于 0。")

    tail_rows = read_last_jsonl_rows(llm_log_file, tail_size)
    candidates = select_candidate_rows(tail_rows)
    selected_rows = choose_samples(candidates, sample_size, seed)
    if not selected_rows:
        raise click.ClickException("末尾样本里没有可重放的 llm_log 记录。")

    generated_at = datetime.now(timezone.utc).isoformat()
    run_token = build_short_hash(
        llm_log_file.as_posix(),
        str(tail_size),
        str(sample_size),
        str(seed),
        model_name,
        generated_at,
    )
    output_prefix = (
        f"llm_log_replay_compare__{safe_slug(llm_log_file.stem, 'llm_log')}__"
        f"{safe_slug(model_name, 'model')}__tail_{tail_size}__k_{len(selected_rows)}__{run_token}"
    )
    summary_file = output_dir / f"{output_prefix}__summary.json"
    samples_file = output_dir / f"{output_prefix}__samples.jsonl"
    if samples_file.exists():
        samples_file.unlink()

    def run_one(sample_index: int, item: dict[str, Any]) -> dict[str, Any]:
        row = item["_row"]
        messages = item["_messages"]
        params = item["_params"]
        old_usage = normalize_usage(item["_old_usage"])
        old_response_text = str(item["_old_response_text"] or "").strip()
        error = None
        new_usage = normalize_usage(None)
        new_response_text = ""
        new_meta: dict[str, Any] = {}
        try:
            new_response_text, raw_usage, new_meta = call_openai_compatible(
                base_url=base_url,
                model_name=model_name,
                messages=messages,
                params=params,
                timeout_sec=timeout_sec,
            )
            new_usage = normalize_usage(raw_usage)
        except Exception as exc:
            error = str(exc)

        record = {
            "sample_index": sample_index,
            "tail_index": int(item["_tail_index"]),
            "timestamp": row.get("timestamp"),
            "log_id": row.get("log_id"),
            "provider": row.get("provider"),
            "context": row.get("context"),
            "old_model_name": row.get("model"),
            "new_model_name": model_name,
            "messages": messages,
            "request_params": params,
            "old_response_text": old_response_text,
            "new_response_text": new_response_text,
            "old_usage": old_usage,
            "new_usage": new_usage,
            "new_latency_ms": float(new_meta.get("latency_ms", 0.0) or 0.0),
            "error": error,
        }
        return record

    sample_records: list[dict[str, Any]] = []
    worker_count = min(max_workers, len(selected_rows))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_map = {
            executor.submit(run_one, sample_index, item): sample_index
            for sample_index, item in enumerate(selected_rows, start=1)
        }
        progress = tqdm(total=len(selected_rows), desc=f"replay | {model_name}", unit="sample")
        for future in as_completed(future_map):
            sample_records.append(future.result())
            progress.update(1)
        progress.close()

    sample_records.sort(key=lambda row: int(row.get("sample_index", 0) or 0))
    for record in sample_records:
        append_jsonl(samples_file, record)

    old_usage_rows = [row["old_usage"] for row in sample_records if isinstance(row.get("old_usage"), dict)]
    new_usage_rows = [row["new_usage"] for row in sample_records if isinstance(row.get("new_usage"), dict)]
    summary_payload = {
        "generated_at": generated_at,
        "llm_log_file": llm_log_file.as_posix(),
        "tail_size": tail_size,
        "sample_size": sample_size,
        "selected_count": len(sample_records),
        "seed": seed,
        "base_url": normalize_openai_base_url(base_url),
        "model_name": model_name,
        "max_workers": max_workers,
        "summary_file": summary_file.as_posix(),
        "samples_file": samples_file.as_posix(),
        "error_count": sum(1 for row in sample_records if has_error(row.get("error"))),
        "old_usage_summary": aggregate_usage(old_usage_rows),
        "new_usage_summary": aggregate_usage(new_usage_rows),
    }
    write_json(summary_file, summary_payload)

    click.echo(f"summary_file = {summary_file.as_posix()}")
    click.echo(f"samples_file = {samples_file.as_posix()}")
    click.echo(f"selected_count = {len(sample_records)}")
    click.echo(f"error_count = {summary_payload['error_count']}")


if __name__ == "__main__":
    cli()
