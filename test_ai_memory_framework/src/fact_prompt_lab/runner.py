from __future__ import annotations

import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import requests
from tqdm import tqdm

from src.experiment_protocol.io import write_json
from src.fact_prompt_lab.renderer import render_official_messages
from src.fact_prompt_lab.schema import FactCase, FactRunResult, PromptSpec
from src.shared_env import load_root_env


LLMResponseFn = Callable[[list[dict[str, str]]], Any]
RETRYABLE_STATUS_CODES = {408, 409, 429, 500, 502, 503, 504}
DEFAULT_HTTP_MAX_ATTEMPTS = 3
DEFAULT_HTTP_RETRY_BACKOFF_SEC = 2


load_root_env()


@dataclass(frozen=True)
class RunIdentity:
    run_key: str
    run_token: str
    fact_cases_md5: str
    prompt_md5: str
    prompt_file_name: str
    results_file: Path
    summary_file: Path


def load_prompt_spec(prompt_file: Path, prompt_name: str | None = None) -> PromptSpec:
    text = prompt_file.read_text(encoding="utf-8")
    return PromptSpec(
        prompt_name=prompt_name or prompt_file.stem,
        prompt_file=str(prompt_file),
        prompt_text=text,
    )


def strip_code_block_markers(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2:
            return "\n".join(lines[1:-1]).strip()
    return stripped


def extract_json_candidate(content: str) -> str:
    stripped = strip_code_block_markers(content)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end >= start:
        return stripped[start : end + 1]
    return stripped


def parse_facts_response(content: str) -> list[str]:
    if not str(content).strip():
        return []
    candidate = extract_json_candidate(content)
    payload = json.loads(candidate)
    facts = payload.get("facts", [])
    if not isinstance(facts, list):
        return []
    return [str(item).strip() for item in facts if str(item).strip()]


def build_prompt_messages(prompt_spec: PromptSpec, input_text: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": prompt_spec.prompt_text},
        {"role": "user", "content": f"Input:\n{input_text}"},
    ]


def normalize_openai_base_url(value: str) -> str:
    base = value.rstrip("/")
    if base.endswith("/v1"):
        return base
    if "/v1/" in f"{base}/":
        return base
    parsed = urlparse(base)
    if parsed.path and parsed.path not in {"", "/"}:
        return base
    return f"{base}/v1"


def resolve_unique_env_value(
    *names: str,
    label: str,
    allow_empty: bool = False,
) -> str:
    values = {name: os.environ.get(name, "").strip() for name in names}
    non_empty_values = {name: value for name, value in values.items() if value}
    unique_values = sorted(set(non_empty_values.values()))
    if not unique_values:
        if allow_empty:
            return ""
        raise RuntimeError(f"缺少 {label} 配置，请显式设置: {', '.join(names)}")
    if len(unique_values) > 1:
        details = ", ".join(f"{name}={value}" for name, value in non_empty_values.items())
        raise RuntimeError(f"{label} 配置冲突，请只保留一个值: {details}")
    return unique_values[0]


def resolve_openai_credentials(
    *,
    base_url_override: str | None = None,
    api_key_override: str | None = None,
    allow_empty_api_key: bool = False,
) -> tuple[str, str]:
    api_key = str(api_key_override or "").strip()
    if not api_key:
        api_key = resolve_unique_env_value(
            "LOCAL_VLLM_API_KEY",
            "VLLM_API_KEY",
            "LLM_API_KEY",
            "OPENAI_API_KEY",
            "MEMORY_LLM_API_KEY",
            label="LLM API Key",
            allow_empty=allow_empty_api_key,
        )
    base_url_value = str(base_url_override or "").strip()
    if not base_url_value:
        base_url_value = resolve_unique_env_value(
            "LLM_BASE_URL",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "MEMORY_LLM_BASE_URL",
            label="LLM Base URL",
        )
    base_url = normalize_openai_base_url(base_url_value)
    return api_key, base_url


def build_openai_response_fn(
    model_name: str,
    timeout_sec: int = 120,
    *,
    base_url_override: str | None = None,
    api_key_override: str | None = None,
    extra_request_params: dict[str, Any] | None = None,
) -> LLMResponseFn:
    api_key, base_url = resolve_openai_credentials(
        base_url_override=base_url_override,
        api_key_override=api_key_override,
        allow_empty_api_key=base_url_override is not None,
    )
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    def call(messages: list[dict[str, str]]) -> dict[str, Any]:
        json_payload = {
            "model": model_name,
            "messages": messages,
            "response_format": {"type": "json_object"},
        }
        if extra_request_params:
            normalized_extra_request_params = dict(extra_request_params)
            extra_body = normalized_extra_request_params.pop("extra_body", None)
            json_payload.update(normalized_extra_request_params)
            if isinstance(extra_body, dict):
                json_payload.update(extra_body)
        response = _post_with_retries(
            f"{base_url}/chat/completions",
            json_payload=json_payload,
            headers=headers,
            timeout_sec=timeout_sec,
        )
        payload = response.json()
        choices = payload.get("choices", [])
        content = ""
        if choices and isinstance(choices[0], dict):
            content = str(choices[0].get("message", {}).get("content", ""))
        usage = payload.get("usage")
        return {"content": content, "usage": usage if isinstance(usage, dict) else None}

    return call


def resolve_openai_model_name(
    *,
    base_url: str,
    api_key: str = "",
    timeout_sec: int = 30,
) -> str:
    normalized_base_url = normalize_openai_base_url(base_url)
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    response = _get_with_retries(
        f"{normalized_base_url}/models",
        headers=headers,
        timeout_sec=timeout_sec,
    )
    payload = response.json()
    models = payload.get("data", [])
    if not isinstance(models, list):
        raise RuntimeError(f"/v1/models 返回格式不合法: {normalized_base_url}")
    for item in models:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id", "")).strip()
        if model_id:
            return model_id
    raise RuntimeError(f"/v1/models 未返回可用模型: {normalized_base_url}")


def _post_with_retries(
    url: str,
    *,
    json_payload: dict[str, Any],
    headers: dict[str, str],
    timeout_sec: int,
    max_attempts: int = DEFAULT_HTTP_MAX_ATTEMPTS,
    retry_backoff_sec: int = DEFAULT_HTTP_RETRY_BACKOFF_SEC,
) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.post(url, json=json_payload, headers=headers, timeout=timeout_sec)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_exc = exc
            if attempt >= max_attempts or not _is_retryable_request_exception(exc):
                raise
            time.sleep(retry_backoff_sec * (2 ** (attempt - 1)))
    assert last_exc is not None
    raise last_exc


def _get_with_retries(
    url: str,
    *,
    headers: dict[str, str],
    timeout_sec: int,
    max_attempts: int = DEFAULT_HTTP_MAX_ATTEMPTS,
    retry_backoff_sec: int = DEFAULT_HTTP_RETRY_BACKOFF_SEC,
) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.get(url, headers=headers, timeout=timeout_sec)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_exc = exc
            if attempt >= max_attempts or not _is_retryable_request_exception(exc):
                raise
            time.sleep(retry_backoff_sec * (2 ** (attempt - 1)))
    assert last_exc is not None
    raise last_exc


def _is_retryable_request_exception(exc: requests.RequestException) -> bool:
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    if isinstance(exc, requests.HTTPError):
        response = exc.response
        return response is not None and response.status_code in RETRYABLE_STATUS_CODES
    return False


def run_fact_case(
    fact_case: FactCase,
    *,
    run_identity: RunIdentity,
    prompt_spec: PromptSpec,
    model_name: str,
    llm_response_fn: LLMResponseFn,
) -> FactRunResult:
    started = time.perf_counter()
    input_text = fact_case.input_text or render_official_messages(fact_case.messages)
    messages = build_prompt_messages(prompt_spec, input_text)
    raw_response = ""
    usage: dict[str, Any] | None = None
    error: str | None = None
    facts: list[str] = []
    try:
        response = llm_response_fn(messages)
        if isinstance(response, dict):
            raw_response = str(response.get("content", ""))
            usage_value = response.get("usage")
            if isinstance(usage_value, dict):
                usage = usage_value
        else:
            raw_response = str(response)
        facts = parse_facts_response(raw_response)
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    return FactRunResult(
        run_key=run_identity.run_key,
        run_token=run_identity.run_token,
        case_id=fact_case.case_id,
        conversation_id=fact_case.conversation_id,
        prompt_name=prompt_spec.prompt_name,
        prompt_file=prompt_spec.prompt_file,
        model_name=model_name,
        ingest_mode=fact_case.ingest_mode,
        messages=fact_case.messages,
        input_text=input_text,
        raw_response=raw_response,
        facts=facts,
        latency_ms=latency_ms,
        usage=usage,
        error=error,
    )


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def load_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def file_md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def safe_slug(value: str, default: str) -> str:
    chars: list[str] = []
    for ch in value:
        if ch.isalnum():
            chars.append(ch.lower())
        elif ch in {"-", "_"}:
            chars.append(ch)
        else:
            chars.append("_")
    slug = "".join(chars).strip("_")
    return slug[:64] or default


def build_run_identity(
    *,
    fact_cases_file: Path,
    prompt_file: Path,
    prompt_name: str,
    model_name: str,
    output_dir: Path | None = None,
) -> RunIdentity:
    fact_cases_md5 = file_md5(fact_cases_file)
    prompt_md5 = file_md5(prompt_file)
    prompt_file_name = prompt_file.name
    run_key = f"{fact_cases_md5}:{prompt_file_name}:{prompt_md5}:{model_name}"
    token = hashlib.md5(run_key.encode("utf-8")).hexdigest()[:12]
    run_token = (
        f"{safe_slug(prompt_name, 'prompt')}__{safe_slug(model_name, 'model')}__"
        f"{fact_cases_md5[:8]}__{prompt_md5[:8]}__{token}"
    )
    base_dir = output_dir or Path("outputs/prompt_lab")
    return RunIdentity(
        run_key=run_key,
        run_token=run_token,
        fact_cases_md5=fact_cases_md5,
        prompt_md5=prompt_md5,
        prompt_file_name=prompt_file_name,
        results_file=base_dir / "results" / f"{run_token}.jsonl",
        summary_file=base_dir / "runs" / f"{run_token}.json",
    )


def build_completed_case_ids(results_file: Path) -> set[str]:
    latest_rows_by_case_id = _build_latest_rows_by_case_id(load_jsonl_rows(results_file))
    return {
        case_id
        for case_id, row in latest_rows_by_case_id.items()
        if not row.get("error")
    }


def _build_latest_rows_by_case_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest_rows_by_case_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        case_id = str(row.get("case_id", "")).strip()
        if case_id:
            latest_rows_by_case_id[case_id] = row
    return latest_rows_by_case_id


def _prepare_fact_results_for_resume(results_file: Path, expected_case_ids: set[str]) -> set[str]:
    if not results_file.exists():
        return set()
    existing_rows = load_jsonl_rows(results_file)
    passthrough_rows = [row for row in existing_rows if str(row.get("case_id", "")).strip() not in expected_case_ids]
    latest_rows_by_case_id = _build_latest_rows_by_case_id(existing_rows)
    retained_rows = list(passthrough_rows)
    completed_case_ids: set[str] = set()
    for case_id in expected_case_ids:
        row = latest_rows_by_case_id.get(case_id)
        if row is None or row.get("error"):
            continue
        retained_rows.append(row)
        completed_case_ids.add(case_id)
    _rewrite_jsonl_file(results_file, retained_rows)
    return completed_case_ids


def _rewrite_jsonl_file(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_fact_cases_with_response_fn(
    *,
    fact_cases: list[dict[str, Any]] | list[FactCase],
    fact_cases_file: Path,
    prompt_file: Path,
    prompt_spec: PromptSpec,
    model_name: str,
    output_dir: Path,
    llm_response_fn: LLMResponseFn,
    max_workers: int = 4,
    progress_position: int | None = None,
) -> dict[str, Any]:
    run_identity = build_run_identity(
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_name=prompt_spec.prompt_name,
        model_name=model_name,
        output_dir=output_dir,
    )
    run_identity.results_file.parent.mkdir(parents=True, exist_ok=True)
    run_identity.summary_file.parent.mkdir(parents=True, exist_ok=True)

    normalized_cases = [case if isinstance(case, FactCase) else FactCase.model_validate(case) for case in fact_cases]
    completed_case_ids = _prepare_fact_results_for_resume(
        run_identity.results_file,
        expected_case_ids={case.case_id for case in normalized_cases},
    )
    pending_cases = [case for case in normalized_cases if case.case_id not in completed_case_ids]

    total_case_count = len(normalized_cases)
    skipped_count = total_case_count - len(pending_cases)
    written_count = 0
    error_count = 0
    max_workers = max(1, min(max_workers, len(pending_cases) or 1))
    progress = tqdm(
        total=total_case_count,
        desc=f"{prompt_spec.prompt_name} | {model_name}",
        unit="case",
        initial=skipped_count,
        leave=True,
        position=progress_position,
    )
    try:
        if max_workers == 1:
            for fact_case in pending_cases:
                result = run_fact_case(
                    fact_case,
                    run_identity=run_identity,
                    prompt_spec=prompt_spec,
                    model_name=model_name,
                    llm_response_fn=llm_response_fn,
                )
                append_jsonl(run_identity.results_file, result.model_dump(mode="json"))
                written_count += 1
                if result.error:
                    error_count += 1
                progress.update(1)
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {
                    executor.submit(
                        run_fact_case,
                        fact_case,
                        run_identity=run_identity,
                        prompt_spec=prompt_spec,
                        model_name=model_name,
                        llm_response_fn=llm_response_fn,
                    ): fact_case.case_id
                    for fact_case in pending_cases
                }
                for future in as_completed(future_map):
                    result = future.result()
                    append_jsonl(run_identity.results_file, result.model_dump(mode="json"))
                    written_count += 1
                    if result.error:
                        error_count += 1
                    progress.update(1)
    finally:
        progress.close()

    result_count = len(build_completed_case_ids(run_identity.results_file))
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_key": run_identity.run_key,
        "run_token": run_identity.run_token,
        "fact_cases_md5": run_identity.fact_cases_md5,
        "prompt_md5": run_identity.prompt_md5,
        "prompt_file_name": run_identity.prompt_file_name,
        "prompt_name": prompt_spec.prompt_name,
        "prompt_file": prompt_spec.prompt_file,
        "model_name": model_name,
        "ingest_mode": normalized_cases[0].ingest_mode if normalized_cases else "",
        "results_file": run_identity.results_file.as_posix(),
        "result_count": result_count,
        "total_case_count": total_case_count,
        "scheduled_count": len(pending_cases),
        "written_count": written_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
    }
    write_json(run_identity.summary_file, summary)
    return {
        "run_key": run_identity.run_key,
        "run_token": run_identity.run_token,
        "results_file": run_identity.results_file.as_posix(),
        "summary_file": run_identity.summary_file.as_posix(),
        "result_count": result_count,
        "total_case_count": total_case_count,
        "scheduled_count": len(pending_cases),
        "written_count": written_count,
        "skipped_count": skipped_count,
        "error_count": error_count,
    }


def build_debug_response_fn() -> LLMResponseFn:
    def call(messages: list[dict[str, str]]) -> dict[str, Any]:
        user_content = messages[-1]["content"] if messages else ""
        first_line = user_content.splitlines()[1] if len(user_content.splitlines()) > 1 else user_content
        fact = first_line.replace("user: ", "").strip() or "DEBUG_FACT"
        return {"content": json.dumps({"facts": [fact]}, ensure_ascii=False), "usage": {"mode": "debug"}}

    return call


def run_openai_fact_cases(
    *,
    fact_cases: list[dict[str, Any]] | list[FactCase],
    fact_cases_file: Path,
    prompt_file: Path,
    prompt_spec: PromptSpec,
    model_name: str,
    output_dir: Path,
    max_workers: int = 4,
    progress_position: int | None = None,
    openai_base_url: str | None = None,
) -> dict[str, Any]:
    response_fn = build_openai_response_fn(model_name, base_url_override=openai_base_url)
    return run_fact_cases_with_response_fn(
        fact_cases=fact_cases,
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_spec=prompt_spec,
        model_name=model_name,
        output_dir=output_dir,
        llm_response_fn=response_fn,
        max_workers=max_workers,
        progress_position=progress_position,
    )
