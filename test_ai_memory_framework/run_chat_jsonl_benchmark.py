from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import click
from tqdm import tqdm

from src.benchmark_pipeline import (
    build_benchmark_report,
    build_framework_report,
    build_prepared_bundle,
    run_retrieve_pass,
    run_write_pass,
)
from src.data_prep.build_dataset import build_dataset_bundle
from src.experiment_protocol.io import write_json
from src.framework_adapters.evermemos_adapter import EverMemOSAdapter
from src.framework_adapters.memos_adapter import MemOSAdapter
from src.framework_adapters.memu_adapter import MemUAdapter
from src.framework_adapters.mem0_adapter import Mem0Adapter
from src.framework_adapters.zep_adapter import ZepAdapter
from src.fact_prompt_lab.runner import resolve_openai_model_name
from src.shared_env import load_root_env


DEFAULT_MODEL_NAME = "gpt-4o-mini"
DEFAULT_INGEST_MODE = "pair_slice"
DEFAULT_MEM0_COLLECTION = "memories"
DEFAULT_MEM0_API_PORT = 18000
DEFAULT_MEMOS_API_PORT = 18001
DEFAULT_ZEP_API_PORT = 18002
DEFAULT_EVER_API_PORT = 1995
DEFAULT_MEMU_API_PORT = 18100
DEFAULT_LLM_BASE_URL = "http://192.168.12.226:7000/"
DEFAULT_EMBEDDING_BASE_URL = "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
DEFAULT_EMBEDDING_MODEL = "text-embedding-v4"


load_root_env()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def load_jsonl_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        records.append(json.loads(line))
    return records


def safe_slug(value: str, default: str) -> str:
    chars = []
    for ch in value:
        if ch.isalnum():
            chars.append(ch.lower())
        elif ch in {"-", "_"}:
            chars.append(ch)
        else:
            chars.append("_")
    slug = "".join(chars).strip("_")
    return slug[:48] or default


def make_run_label(debug: bool, explicit: str | None) -> str:
    if explicit:
        return explicit
    prefix = "debug" if debug else "bench"
    return f"{prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"


def make_effective_run_label(run_prefix: str, explicit: str | None) -> str:
    value = str(explicit or "").strip()
    if value:
        return value
    return run_prefix


def mem0_collection_name_for_run(run_prefix: str, embedding_dims: int) -> str:
    suffix = f"__d{embedding_dims}"
    max_token_len = max(8, 63 - len(DEFAULT_MEM0_COLLECTION) - 2 - len(suffix))
    token = safe_slug(run_prefix, "run")[:max_token_len]
    return f"{DEFAULT_MEM0_COLLECTION}__{token}{suffix}"


def memos_mem_cube_name_for_run(run_prefix: str) -> str:
    token = safe_slug(run_prefix, "run")
    return f"default_cube__{token}"


def artifact_token(value: str | None, default: str) -> str:
    return safe_slug(value or default, default)


def window_10_batch_count(cases: list[dict[str, Any]]) -> int:
    total = 0
    for case in cases:
        train_turns = case.get("train_turns", [])
        if not train_turns:
            continue
        total += (len(train_turns) + 9) // 10
    return total


def env_first(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return default


def resolve_unique_env_value(*names: str, label: str) -> str:
    values = {name: os.environ.get(name, "").strip() for name in names}
    non_empty_values = {name: value for name, value in values.items() if value}
    unique_values = sorted(set(non_empty_values.values()))
    if not unique_values:
        raise RuntimeError(f"缺少 {label} 配置，请显式设置: {', '.join(names)}")
    if len(unique_values) > 1:
        details = ", ".join(f"{name}={value}" for name, value in non_empty_values.items())
        raise RuntimeError(f"{label} 配置冲突，请只保留一个值: {details}")
    return unique_values[0]


def normalize_openai_base_url(value: str) -> str:
    base = value.rstrip("/")
    if base.endswith("/v1"):
        return base
    if "/v1/" in f"{base}/":
        return base
    return f"{base}/v1"


def resolve_http_api_base(api_base: str | None, api_port: int | None, default_port: int) -> str:
    if api_base:
        return str(api_base).rstrip("/")
    port = api_port or default_port
    return f"http://localhost:{port}"


def build_adapter(
    *,
    framework: str,
    model_name: str,
    ingest_mode: str,
    run_prefix: str,
    run_label: str,
    adapter_config: dict[str, Any] | None = None,
) -> Any:
    adapter_config = adapter_config or {}
    if framework == "mem0":
        mem0_embedding_dims = int(env_first("MEM0_EMBEDDING_DIMS", "DASHSCOPE_EMBEDDING_DIMS", default="1024"))
        collection_name = adapter_config.get("collection_name") or mem0_collection_name_for_run(
            run_prefix,
            mem0_embedding_dims,
        )
        local_vllm_endpoint = str(adapter_config.get("local_vllm_endpoint") or "").strip()
        llm_model_name = str(adapter_config.get("llm_model") or model_name)
        llm_base_url = ""
        if local_vllm_endpoint:
            llm_base_url = normalize_openai_base_url(local_vllm_endpoint)
        else:
            llm_base_url = normalize_openai_base_url(
                resolve_unique_env_value(
                    "LLM_BASE_URL",
                    "OPENAI_BASE_URL",
                    "OPENAI_API_BASE",
                    "MEMORY_LLM_BASE_URL",
                    label="mem0 LLM Base URL",
                )
            )
        if local_vllm_endpoint and "llm_model" not in adapter_config:
            llm_model_name = resolve_openai_model_name(base_url=llm_base_url)
        mem0_api_port = int(adapter_config.get("api_port") or os.environ.get("MEM0_API_PORT", str(DEFAULT_MEM0_API_PORT)))
        mem0_api_base = resolve_http_api_base(
            adapter_config.get("api_base") or os.environ.get("MEM0_API_BASE"),
            mem0_api_port,
            DEFAULT_MEM0_API_PORT,
        )
        args = SimpleNamespace(
            mem0_api_base=mem0_api_base,
            mem0_api_port=mem0_api_port,
            mem0_pg_host=os.environ.get("MEM0_PG_HOST", "localhost"),
            mem0_pg_port=int(os.environ.get("MEM0_PG_PORT", "8432")),
            mem0_pg_dbname=os.environ.get("MEM0_PG_DBNAME", "postgres"),
            mem0_pg_user=os.environ.get("MEM0_PG_USER", "postgres"),
            mem0_pg_password=os.environ.get("MEM0_PG_PASSWORD", "postgres"),
            mem0_collection_name=collection_name,
            mem0_embedding_model=resolve_unique_env_value(
                "MEM0_EMBEDDING_MODEL",
                "DASHSCOPE_EMBEDDING_MODEL",
                "MEMORY_MEM0_EMBEDDING_MODEL",
                label="mem0 embedding model",
            ),
            mem0_embedding_dims=mem0_embedding_dims,
            mem0_embedding_timeout_sec=int(env_first("MEM0_EMBEDDING_TIMEOUT_SEC", default="30")),
            mem0_reranker_model=os.environ.get("MEM0_RERANKER_MODEL", model_name),
            mem0_reranker_top_k=int(os.environ.get("MEM0_RERANKER_TOP_K", "10")),
            mem0_reranker_max_tokens=int(os.environ.get("MEM0_RERANKER_MAX_TOKENS", "60")),
            mem0_llm_model=llm_model_name,
            mem0_fact_prompt=adapter_config.get("fact_prompt"),
            mem0_fact_prompt_file=adapter_config.get("fact_prompt_file"),
            mem0_update_prompt=adapter_config.get("update_prompt"),
            mem0_update_prompt_file=adapter_config.get("update_prompt_file"),
            mem0_enable_thinking=adapter_config.get("enable_thinking"),
            mem0_local_vllm_endpoint=llm_base_url if local_vllm_endpoint else None,
        )
        env_map = {
            "LLM_API_KEY": resolve_unique_env_value(
                "LLM_API_KEY",
                "OPENAI_API_KEY",
                "MEMORY_LLM_API_KEY",
                label="mem0 LLM API Key",
            ),
            "LLM_BASE_URL": llm_base_url,
            "VECTORIZE_API_KEY": resolve_unique_env_value(
                "DASHSCOPE_API_KEY",
                label="mem0 embedding API Key",
            ),
            "VECTORIZE_BASE_URL": resolve_unique_env_value(
                "DASHSCOPE_EMBEDDING_BASE_URL",
                label="mem0 embedding Base URL",
            ),
        }
        adapter = Mem0Adapter(args=args, env_map=env_map, model_name=model_name, ingest_mode=ingest_mode)
        adapter.run_prefix = run_prefix
        adapter.run_label = run_label
        return adapter
    if framework == "evermemos":
        ever_api_port = int(adapter_config.get("api_port") or os.environ.get("EVER_API_PORT", str(DEFAULT_EVER_API_PORT)))
        ever_api_base = resolve_http_api_base(
            adapter_config.get("api_base") or os.environ.get("EVER_API_BASE"),
            ever_api_port,
            DEFAULT_EVER_API_PORT,
        )
        args = SimpleNamespace(
            ever_api_base=ever_api_base,
            ever_api_port=ever_api_port,
            ever_post_sleep_sec=float(os.environ.get("EVER_POST_SLEEP_SEC", "0")),
            ever_wait_episodic_timeout_sec=int(os.environ.get("EVER_WAIT_EPISODIC_TIMEOUT_SEC", "30")),
            ever_scene=adapter_config.get("scene") or os.environ.get("EVER_SCENE", "assistant"),
        )
        adapter = EverMemOSAdapter(args=args, model_name=model_name, ingest_mode=ingest_mode)
        adapter.run_prefix = run_prefix
        adapter.run_label = run_label
        return adapter
    if framework == "memos":
        memos_api_port = int(adapter_config.get("api_port") or os.environ.get("MEMOS_API_PORT", str(DEFAULT_MEMOS_API_PORT)))
        memos_api_base = resolve_http_api_base(
            adapter_config.get("api_base") or os.environ.get("MEMOS_API_BASE"),
            memos_api_port,
            DEFAULT_MEMOS_API_PORT,
        )
        args = SimpleNamespace(
            memos_api_base=memos_api_base,
            memos_api_port=memos_api_port,
            memos_mem_cube_id=adapter_config.get("mem_cube_id") or memos_mem_cube_name_for_run(run_prefix),
            memos_search_mode=adapter_config.get("search_mode") or os.environ.get("MEMOS_SEARCH_MODE", "fast"),
            memos_add_mode=os.environ.get("MEMOS_ADD_MODE", "async"),
            memos_add_timeout_sec=float(os.environ.get("MEMOS_ADD_TIMEOUT_SEC", "30")),
            memos_wait_timeout_sec=float(os.environ.get("MEMOS_WAIT_TIMEOUT_SEC", "180")),
            memos_poll_interval_sec=float(os.environ.get("MEMOS_POLL_INTERVAL_SEC", "0.5")),
            memos_message_batch_size=int(os.environ.get("MEMOS_MESSAGE_BATCH_SIZE", "20")),
        )
        adapter = MemOSAdapter(args=args, model_name=model_name, ingest_mode=ingest_mode)
        adapter.run_prefix = run_prefix
        adapter.run_label = run_label
        return adapter
    if framework == "memu":
        memu_api_port = int(adapter_config.get("api_port") or os.environ.get("MEMU_API_PORT", str(DEFAULT_MEMU_API_PORT)))
        memu_api_base = resolve_http_api_base(
            adapter_config.get("api_base") or os.environ.get("MEMU_API_BASE"),
            memu_api_port,
            DEFAULT_MEMU_API_PORT,
        )
        args = SimpleNamespace(
            memu_api_base=memu_api_base,
            memu_api_port=memu_api_port,
            memu_poll_interval_sec=float(os.environ.get("MEMU_POLL_INTERVAL_SEC", "1")),
            memu_task_timeout_sec=float(os.environ.get("MEMU_TASK_TIMEOUT_SEC", "120")),
            memu_task_timeout_per_message_sec=float(os.environ.get("MEMU_TASK_TIMEOUT_PER_MESSAGE_SEC", "3")),
            memu_message_batch_size=int(os.environ.get("MEMU_MESSAGE_BATCH_SIZE", "20")),
        )
        adapter = MemUAdapter(args=args, model_name=model_name, ingest_mode=ingest_mode)
        adapter.run_prefix = run_prefix
        adapter.run_label = run_label
        return adapter
    if framework == "zep":
        zep_api_port = int(adapter_config.get("api_port") or os.environ.get("ZEP_API_PORT", str(DEFAULT_ZEP_API_PORT)))
        zep_api_base = resolve_http_api_base(
            adapter_config.get("api_base") or os.environ.get("ZEP_API_BASE"),
            zep_api_port,
            DEFAULT_ZEP_API_PORT,
        )
        args = SimpleNamespace(
            zep_api_base=zep_api_base,
            zep_api_port=zep_api_port,
            zep_api_secret=adapter_config.get("api_secret") or os.environ.get("ZEP_API_SECRET") or "zep-local-dev-secret",
            zep_poll_interval_sec=float(os.environ.get("ZEP_POLL_INTERVAL_SEC", "1")),
            zep_snapshot_timeout_sec=float(os.environ.get("ZEP_SNAPSHOT_TIMEOUT_SEC", "5")),
            zep_retrieve_settle_sec=float(os.environ.get("ZEP_RETRIEVE_SETTLE_SEC", "15")),
        )
        adapter = ZepAdapter(args=args, model_name=model_name, ingest_mode=ingest_mode)
        adapter.run_prefix = run_prefix
        adapter.run_label = run_label
        return adapter
    raise click.ClickException(f"不支持的 framework: {framework}")


def collect_adapter_config(adapter: Any) -> dict[str, Any]:
    if getattr(adapter, "framework", "") == "mem0":
        return {
            "api_base": getattr(getattr(adapter, "args", None), "mem0_api_base", None) or getattr(adapter, "base_url", None),
            "api_port": getattr(getattr(adapter, "args", None), "mem0_api_port", None),
            "collection_name": getattr(getattr(adapter, "args", None), "mem0_collection_name", None),
            "llm_model": getattr(getattr(adapter, "args", None), "mem0_llm_model", None),
            "local_vllm_endpoint": getattr(getattr(adapter, "args", None), "mem0_local_vllm_endpoint", None),
            "fact_prompt_file": getattr(getattr(adapter, "args", None), "mem0_fact_prompt_file", None),
            "update_prompt_file": getattr(getattr(adapter, "args", None), "mem0_update_prompt_file", None),
        }
    if getattr(adapter, "framework", "") == "evermemos":
        return {
            "api_base": getattr(getattr(adapter, "args", None), "ever_api_base", None) or getattr(adapter, "base_url", None),
            "api_port": getattr(getattr(adapter, "args", None), "ever_api_port", None),
            "scene": getattr(adapter, "scene", None),
        }
    if getattr(adapter, "framework", "") == "memu":
        return {
            "api_base": getattr(getattr(adapter, "args", None), "memu_api_base", None) or getattr(adapter, "base_url", None),
            "api_port": getattr(getattr(adapter, "args", None), "memu_api_port", None),
        }
    if getattr(adapter, "framework", "") == "memos":
        return {
            "api_base": getattr(getattr(adapter, "args", None), "memos_api_base", None) or getattr(adapter, "base_url", None),
            "api_port": getattr(getattr(adapter, "args", None), "memos_api_port", None),
            "mem_cube_id": getattr(getattr(adapter, "args", None), "memos_mem_cube_id", None),
            "search_mode": getattr(getattr(adapter, "args", None), "memos_search_mode", None),
        }
    if getattr(adapter, "framework", "") == "zep":
        return {
            "api_base": getattr(getattr(adapter, "args", None), "zep_api_base", None) or getattr(adapter, "base_url", None),
            "api_port": getattr(getattr(adapter, "args", None), "zep_api_port", None),
            "api_secret": None,
        }
    return {}


def load_prepared_cases(prepared_file: Path) -> dict[str, Any]:
    payload = load_json(prepared_file)
    payload.setdefault("cases", [])
    payload.setdefault("dataset_manifest", {})
    return payload


def build_write_result_target(output_dir: Path, framework: str, model_name: str, ingest_mode: str, run_label: str) -> Path:
    return output_dir / "write_runs" / (
        f"{artifact_token(framework, 'framework')}__"
        f"{artifact_token(model_name, 'model')}__"
        f"{artifact_token(ingest_mode, 'ingest')}__"
        f"{artifact_token(run_label, 'run')}.json"
    )


def build_write_checkpoint_path(target: Path) -> Path:
    return target.parent / "checkpoints" / f"{target.stem}.jsonl"


def load_existing_write_results(target: Path, checkpoint_path: Path) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    if target.exists():
        payload = load_json(target)
        for item in payload.get("conversation_results", []):
            conversation_id = item.get("conversation_id")
            if conversation_id:
                results[conversation_id] = item
    for item in load_jsonl_records(checkpoint_path):
        conversation_id = item.get("conversation_id")
        if conversation_id:
            results[conversation_id] = item
    return results


def collect_write_errors(conversation_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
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
    return errors


def merge_conversation_results(
    cases: list[dict[str, Any]],
    existing_results: dict[str, dict[str, Any]],
    new_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    new_results_by_id = {
        result["conversation_id"]: result for result in new_results if isinstance(result, dict) and result.get("conversation_id")
    }
    merged: list[dict[str, Any]] = []
    for case in cases:
        conversation_id = case.get("conversation_id")
        if conversation_id in new_results_by_id:
            merged.append(new_results_by_id[conversation_id])
        elif conversation_id in existing_results:
            merged.append(existing_results[conversation_id])
    return merged


def summarize_debug_hits(retrieval_results: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for conversation in retrieval_results:
        for query_result in conversation.get("query_results", []):
            lines.append(f"query: {query_result.get('query_text', '')[:120]}")
            for item in query_result.get("response_items", [])[:3]:
                lines.append(
                    f"  - score={item.get('score')} title={item.get('title', '')[:60]} content={item.get('content', '')[:120]}"
                )
    return lines


@click.group()
def cli() -> None:
    """Chat JSONL benchmark CLI."""


@cli.command()
@click.argument("input_jsonl", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output-dir", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--seed", default=7, show_default=True, type=int)
@click.option("--query-ratio", default=0.3, show_default=True, type=float)
@click.option("--prepared-name", default="prepared_cases.json", show_default=True, type=str)
@click.option("--max-users", type=int, default=None, help="最多保留多少个 user_id。")
@click.option("--debug", is_flag=True, help="生成最小调试数据集。")
def prepare(
    input_jsonl: Path,
    output_dir: Path,
    seed: int,
    query_ratio: float,
    prepared_name: str,
    max_users: int | None,
    debug: bool,
) -> None:
    bundle = build_dataset_bundle(
        input_jsonl,
        seed=seed,
        query_ratio=query_ratio,
        max_users=1 if debug else max_users,
        max_messages_per_conversation=100 if debug else None,
    )
    prepared = build_prepared_bundle(bundle)
    if debug and prepared["cases"]:
        prepared["cases"] = prepared["cases"][:1]
        prepared["cases"][0]["query_turns"] = prepared["cases"][0].get("query_turns", [])[:1]
    output_path = output_dir / prepared_name
    write_json(output_path, prepared)
    click.echo(f"Prepared completed: {output_path}")
    cases = prepared.get("cases", [])
    click.echo(f"conversation_count = {bundle['dataset_manifest'].get('conversation_count', len(cases))}")
    click.echo(f"prepared_cases = {len(cases)}")
    click.echo(f"query_turn_count = {sum(len(case.get('query_turns', [])) for case in cases)}")
    click.echo(f"train_turn_count = {sum(len(case.get('train_turns', [])) for case in cases)}")
    click.echo(f"retrieval_pool_turn_count = {sum(len(case.get('retrieval_pool_turns', [])) for case in cases)}")
    click.echo(f"window_10_batch_count = {window_10_batch_count(cases)}")


@cli.command()
@click.option("--framework", required=True, type=click.Choice(["mem0", "evermemos", "memu", "memos", "zep"]))
@click.option("--prepared-file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output-dir", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--model-name", default=DEFAULT_MODEL_NAME, show_default=True)
@click.option(
    "--ingest-mode",
    default=DEFAULT_INGEST_MODE,
    show_default=True,
    type=click.Choice(["user_only", "pair_slice", "window_10"]),
)
@click.option("--mem0-api-port", type=int, default=None, help="mem0 HTTP 端口，默认读环境变量或 18000。")
@click.option("--mem0-api-base", type=str, default=None, help="mem0 HTTP base URL，传入后优先级高于端口。")
@click.option("--mem0-fact-prompt-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="mem0 自定义 fact 提取 prompt 文件，仅 framework=mem0 时生效。")
@click.option("--mem0-update-prompt-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="mem0 自定义 update prompt 文件，仅 framework=mem0 时生效。")
@click.option("--mem0-enable-thinking/--mem0-disable-thinking", default=None, help="mem0 主 LLM 是否透传 chat_template_kwargs.enable_thinking；仅 framework=mem0 时生效。")
@click.option("--local-vllm-endpoint", type=str, default="", help="本地 vLLM OpenAI 兼容 endpoint，仅 framework=mem0 时生效。")
@click.option("--ever-api-port", type=int, default=None, help="EverMemOS HTTP 端口，默认读环境变量或 1995。")
@click.option("--ever-api-base", type=str, default=None, help="EverMemOS HTTP base URL，传入后优先级高于端口。")
@click.option("--memos-api-port", type=int, default=None, help="MemOS HTTP 端口，默认读环境变量或 18001。")
@click.option("--memos-api-base", type=str, default=None, help="MemOS HTTP base URL，传入后优先级高于端口。")
@click.option("--memu-api-port", type=int, default=None, help="MemU HTTP 端口，默认读环境变量或 18100。")
@click.option("--memu-api-base", type=str, default=None, help="MemU HTTP base URL，传入后优先级高于端口。")
@click.option("--zep-api-port", type=int, default=None, help="Zep HTTP 端口，默认读环境变量或 18002。")
@click.option("--zep-api-base", type=str, default=None, help="Zep HTTP base URL，传入后优先级高于端口。")
@click.option("--max-workers", type=int, default=4, show_default=True, help="写入并发数，按 conversation 级并发。")
@click.option("--run-prefix", required=True, type=str, help="本次写入的数据库隔离前缀，必须每次显式传入。")
@click.option("--run-label", default=None)
@click.option("--resume", is_flag=True, help="从 checkpoint 或已有结果文件续跑，按 conversation_id 跳过已完成项。")
@click.option("--debug", is_flag=True, help="输出额外调试信息。")
def write(
    framework: str,
    prepared_file: Path,
    output_dir: Path,
    model_name: str,
    ingest_mode: str,
    mem0_api_port: int | None,
    mem0_api_base: str | None,
    mem0_fact_prompt_file: Path | None,
    mem0_update_prompt_file: Path | None,
    mem0_enable_thinking: bool | None,
    local_vllm_endpoint: str,
    ever_api_port: int | None,
    ever_api_base: str | None,
    memos_api_port: int | None,
    memos_api_base: str | None,
    memu_api_port: int | None,
    memu_api_base: str | None,
    zep_api_port: int | None,
    zep_api_base: str | None,
    max_workers: int,
    run_prefix: str,
    run_label: str | None,
    resume: bool,
    debug: bool,
) -> None:
    normalized_local_vllm_endpoint = str(local_vllm_endpoint).strip()
    if framework == "mem0" and normalized_local_vllm_endpoint:
        model_name = resolve_openai_model_name(base_url=normalized_local_vllm_endpoint)
        click.echo(f"Resolved local vLLM model: {model_name}")
    prepared = load_prepared_cases(prepared_file)
    resolved_run_label = make_effective_run_label(run_prefix, run_label)
    target = build_write_result_target(output_dir, framework, model_name, ingest_mode, resolved_run_label)
    checkpoint_path = build_write_checkpoint_path(target)
    if not resume:
        if checkpoint_path.exists():
            checkpoint_path.unlink()
        if target.exists():
            target.unlink()
    adapter_config: dict[str, Any] = {}
    if framework != "mem0" and any([mem0_fact_prompt_file, mem0_update_prompt_file, normalized_local_vllm_endpoint]):
        raise click.ClickException("--mem0-fact-prompt-file / --mem0-update-prompt-file / --local-vllm-endpoint 当前仅支持 framework=mem0。")
    if framework == "mem0":
        if mem0_api_port is not None:
            adapter_config["api_port"] = mem0_api_port
        if mem0_api_base:
            adapter_config["api_base"] = mem0_api_base
        if mem0_fact_prompt_file is not None:
            adapter_config["fact_prompt"] = mem0_fact_prompt_file.read_text(encoding="utf-8")
            adapter_config["fact_prompt_file"] = mem0_fact_prompt_file.as_posix()
        if mem0_update_prompt_file is not None:
            adapter_config["update_prompt"] = mem0_update_prompt_file.read_text(encoding="utf-8")
            adapter_config["update_prompt_file"] = mem0_update_prompt_file.as_posix()
        if mem0_enable_thinking is not None:
            adapter_config["enable_thinking"] = mem0_enable_thinking
        if normalized_local_vllm_endpoint:
            adapter_config["local_vllm_endpoint"] = normalized_local_vllm_endpoint
            adapter_config["llm_model"] = model_name
            adapter_config.setdefault("enable_thinking", True)
    if framework == "evermemos":
        if ever_api_port is not None:
            adapter_config["api_port"] = ever_api_port
        if ever_api_base:
            adapter_config["api_base"] = ever_api_base
    if framework == "memu":
        if memu_api_port is not None:
            adapter_config["api_port"] = memu_api_port
        if memu_api_base:
            adapter_config["api_base"] = memu_api_base
    if framework == "memos":
        if memos_api_port is not None:
            adapter_config["api_port"] = memos_api_port
        if memos_api_base:
            adapter_config["api_base"] = memos_api_base
    if framework == "zep":
        if zep_api_port is not None:
            adapter_config["api_port"] = zep_api_port
        if zep_api_base:
            adapter_config["api_base"] = zep_api_base
    adapter = build_adapter(
        framework=framework,
        model_name=model_name,
        ingest_mode=ingest_mode,
        run_prefix=run_prefix,
        run_label=resolved_run_label,
        adapter_config=adapter_config,
    )
    cases = prepared.get("cases", [])
    existing_results = load_existing_write_results(target, checkpoint_path) if resume else {}
    pending_cases = [case for case in cases if case.get("conversation_id") not in existing_results]
    with tqdm(total=len(cases), initial=len(existing_results), desc=f"Writing {framework}", unit="conv") as bar:
        summary = run_write_pass(
            pending_cases,
            adapter,
            progress_callback=lambda _current, _total: bar.update(1),
            max_workers=max_workers,
            result_callback=lambda result: append_jsonl(checkpoint_path, result),
        )
    conversation_results = merge_conversation_results(cases, existing_results, summary["conversation_results"])
    errors = collect_write_errors(conversation_results)
    raw_storage_path: str | None = None
    raw_storage_error: str | None = None
    try:
        raw_storage_path = str(adapter.export_raw_storage(conversation_results, output_dir))
    except Exception as exc:  # noqa: BLE001
        raw_storage_error = f"{type(exc).__name__}:{exc}"
    payload = {
        "framework": framework,
        "model_name": model_name,
        "ingest_mode": ingest_mode,
        "run_prefix": run_prefix,
        "run_label": resolved_run_label,
        "resumed": resume,
        "resumed_count": len(existing_results),
        "pending_count": len(pending_cases),
        "prepared_file": str(prepared_file),
        "adapter_config": collect_adapter_config(adapter),
        "conversation_count": len(cases),
        "checkpoint_path": str(checkpoint_path),
        "raw_storage_path": raw_storage_path,
        "raw_storage_error": raw_storage_error,
        "conversation_results": conversation_results,
        "errors": errors,
    }
    write_json(target, payload)
    if debug:
        click.echo(f"framework={framework} model={model_name} ingest_mode={ingest_mode} run_label={resolved_run_label}")
        click.echo(f"run_prefix={run_prefix}")
        click.echo(f"write_result={target}")
        click.echo(f"checkpoint={checkpoint_path}")
        click.echo(f"raw_storage={raw_storage_path}")
    click.echo(f"Write completed: {target}")


@cli.command()
@click.option("--prepared-file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--write-result", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--query-mode", required=True, type=click.Choice(["query_only", "ctx_plus_query"]))
@click.option("--output-dir", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--limit", default=5, show_default=True, type=int)
@click.option("--mem0-api-port", type=int, default=None, help="mem0 HTTP 端口，默认优先使用 write_result 中记录的地址。")
@click.option("--mem0-api-base", type=str, default=None, help="mem0 HTTP base URL，传入后优先级高于端口。")
@click.option("--ever-api-port", type=int, default=None, help="EverMemOS HTTP 端口，默认优先使用 write_result 中记录的地址。")
@click.option("--ever-api-base", type=str, default=None, help="EverMemOS HTTP base URL，传入后优先级高于端口。")
@click.option("--memos-api-port", type=int, default=None, help="MemOS HTTP 端口，默认优先使用 write_result 中记录的地址。")
@click.option("--memos-api-base", type=str, default=None, help="MemOS HTTP base URL，传入后优先级高于端口。")
@click.option("--memu-api-port", type=int, default=None, help="MemU HTTP 端口，默认优先使用 write_result 中记录的地址。")
@click.option("--memu-api-base", type=str, default=None, help="MemU HTTP base URL，传入后优先级高于端口。")
@click.option("--zep-api-port", type=int, default=None, help="Zep HTTP 端口，默认优先使用 write_result 中记录的地址。")
@click.option("--zep-api-base", type=str, default=None, help="Zep HTTP base URL，传入后优先级高于端口。")
@click.option("--debug", is_flag=True, help="输出额外调试信息。")
def retrieve(
    prepared_file: Path,
    write_result: Path,
    query_mode: str,
    output_dir: Path,
    limit: int,
    mem0_api_port: int | None,
    mem0_api_base: str | None,
    ever_api_port: int | None,
    ever_api_base: str | None,
    memos_api_port: int | None,
    memos_api_base: str | None,
    memu_api_port: int | None,
    memu_api_base: str | None,
    zep_api_port: int | None,
    zep_api_base: str | None,
    debug: bool,
) -> None:
    prepared = load_prepared_cases(prepared_file)
    write_payload = load_json(write_result)
    framework = write_payload["framework"]
    model_name = write_payload["model_name"]
    ingest_mode = write_payload["ingest_mode"]
    run_prefix = write_payload.get("run_prefix", write_payload["run_label"])
    run_label = write_payload["run_label"]
    adapter_config = dict(write_payload.get("adapter_config", {}))
    if framework == "mem0":
        if mem0_api_port is not None:
            adapter_config["api_port"] = mem0_api_port
        if mem0_api_base:
            adapter_config["api_base"] = mem0_api_base
    if framework == "evermemos":
        if ever_api_port is not None:
            adapter_config["api_port"] = ever_api_port
        if ever_api_base:
            adapter_config["api_base"] = ever_api_base
    if framework == "memu":
        if memu_api_port is not None:
            adapter_config["api_port"] = memu_api_port
        if memu_api_base:
            adapter_config["api_base"] = memu_api_base
    if framework == "memos":
        if memos_api_port is not None:
            adapter_config["api_port"] = memos_api_port
        if memos_api_base:
            adapter_config["api_base"] = memos_api_base
    if framework == "zep":
        if zep_api_port is not None:
            adapter_config["api_port"] = zep_api_port
        if zep_api_base:
            adapter_config["api_base"] = zep_api_base
    adapter = build_adapter(
        framework=framework,
        model_name=model_name,
        ingest_mode=ingest_mode,
        run_prefix=run_prefix,
        run_label=run_label,
        adapter_config=adapter_config,
    )
    total_queries = sum(len(case.get("query_turns", [])) for case in prepared.get("cases", []))
    with tqdm(total=total_queries, desc=f"Retrieving {framework}", unit="query") as bar:
        results = run_retrieve_pass(
            prepared.get("cases", []),
            write_payload,
            adapter,
            query_mode=query_mode,
            limit=limit,
            progress_callback=lambda _current, _total: bar.update(1),
        )
    error_count = sum(1 for conversation in results for item in conversation.get("query_results", []) if item.get("error"))
    payload = {
        "framework": framework,
        "model_name": model_name,
        "ingest_mode": ingest_mode,
        "run_prefix": run_prefix,
        "run_label": run_label,
        "query_mode": query_mode,
        "prepared_file": str(prepared_file),
        "write_result": str(write_result),
        "error_count": error_count,
        "results": results,
    }
    target = output_dir / "retrieval_runs" / (
        f"{artifact_token(framework, 'framework')}__"
        f"{artifact_token(model_name, 'model')}__"
        f"{artifact_token(ingest_mode, 'ingest')}__"
        f"{artifact_token(run_label, 'run')}__"
        f"{artifact_token(query_mode, 'query')}.json"
    )
    write_json(target, payload)
    if debug:
        for line in summarize_debug_hits(results):
            click.echo(line)
    click.echo(f"Retrieve completed: {target}")


@cli.command()
@click.option("--prepared-file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output-dir", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--debug", is_flag=True, help="仅汇总当前输出目录。")
def report(prepared_file: Path, output_dir: Path, debug: bool) -> None:
    prepared = load_prepared_cases(prepared_file)
    write_runs_dir = output_dir / "write_runs"
    retrieval_runs_dir = output_dir / "retrieval_runs"

    write_payloads = [load_json(path) for path in sorted(write_runs_dir.glob("*.json"))]
    retrieval_payloads = [load_json(path) for path in sorted(retrieval_runs_dir.glob("*.json"))]
    grouped_retrievals: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    grouped_run_prefixes: dict[tuple[str, str, str, str], str | None] = {}
    query_modes: set[str] = set()
    for payload in retrieval_payloads:
        key = (
            payload.get("framework", ""),
            payload.get("model_name", ""),
            payload.get("ingest_mode", ""),
            payload.get("run_label", ""),
        )
        grouped_retrievals.setdefault(key, []).extend(payload.get("results", []))
        grouped_run_prefixes[key] = payload.get("run_prefix")
        if payload.get("query_mode"):
            query_modes.add(payload["query_mode"])

    framework_runs: list[dict[str, Any]] = []
    for payload in write_payloads:
        key = (
            payload.get("framework", ""),
            payload.get("model_name", ""),
            payload.get("ingest_mode", ""),
            payload.get("run_label", ""),
        )
        framework_runs.append(
            build_framework_report(
                framework=payload["framework"],
                model_name=payload["model_name"],
                ingest_mode=payload["ingest_mode"],
                run_prefix=payload.get("run_prefix", grouped_run_prefixes.get(key)),
                run_label=payload.get("run_label"),
                write_summary=payload,
                conversations=grouped_retrievals.get(key, []),
            )
        )

    report_payload = build_benchmark_report(
        source_file=prepared.get("source_file", ""),
        config={
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "query_modes": sorted(query_modes),
            "prepared_file": str(prepared_file),
            "debug": debug,
        },
        framework_runs=framework_runs,
    )
    target = output_dir / "benchmark_report.json"
    write_json(target, report_payload)
    click.echo(f"Report completed: {target}")


if __name__ == "__main__":
    cli()
