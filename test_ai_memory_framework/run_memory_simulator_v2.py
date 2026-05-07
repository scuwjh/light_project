from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib import request

import click
import tomllib

from run_memory_simulator import (
    DEFAULT_FACT_PROMPT_FILE,
    DEFAULT_INPUT_FILE,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_UPDATE_PROMPT_FILE,
    build_sample_row_limit,
    build_sampled_input_fingerprint,
    build_simulation_cases_from_raw_file,
    looks_like_http_url,
)
from src.fact_prompt_lab.runner import load_prompt_spec
from src.memory_simulator.runner import load_update_prompt_spec, run_memory_api_simulation_cases
from src.shared_env import load_root_env


DEFAULT_MEMORY_API_BASE_URL = "http://127.0.0.1:8091"
DEFAULT_MEMORY_API_LABEL = "light_memory"
DEFAULT_LLM_LOG_FILE = Path("/data/shi/online/release/light_memory/logs/mem0_llm_log.jsonl")
DEFAULT_NTFY_URL = "https://ntfy.shiluan.space/codex"


def load_light_memory_config(config_path: Path) -> dict[str, Any]:
    """从 light_memory 的 toml 配置中推断 simulator 所需参数。"""
    with open(config_path, "rb") as f:
        data = tomllib.load(f)

    server = data.get("server", {})
    host = server.get("host", "127.0.0.1")
    port = server.get("port", 8091)
    memory_api_base_url = f"http://{host}:{port}"

    mem0 = data.get("mem0", {})
    history_db_path_raw = mem0.get("history_db_path")
    history_db_path = Path(history_db_path_raw) if history_db_path_raw else None

    llm_config = mem0.get("llm", {}).get("config", {})
    llm_log_file_raw = llm_config.get("request_response_log_path")
    llm_log_file = Path(llm_log_file_raw) if llm_log_file_raw else None

    runtime = data.get("runtime", {})
    runtime_key = runtime.get("runtime_key", DEFAULT_MEMORY_API_LABEL)

    return {
        "memory_api_base_url": memory_api_base_url,
        "history_db_path": history_db_path,
        "llm_log_file": llm_log_file,
        "memory_api_label": runtime_key,
    }


def resolve_config_path(root_dir: Path | None, inferred: Path | None) -> Path | None:
    """解析相对路径：若路径相对，则视为相对于 light_memory 项目根目录。"""
    if inferred is None:
        return None
    if inferred.is_absolute():
        return inferred
    if root_dir is None:
        return inferred
    return (root_dir / inferred).resolve()


load_root_env()


def get_git_branch(cwd: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "unknown"
    branch = result.stdout.strip()
    return branch or "unknown"


def get_env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def build_notification_context() -> dict[str, str]:
    cwd = Path.cwd()
    return {
        "server_name": socket.gethostname(),
        "cwd": str(cwd),
        "git_branch": get_git_branch(cwd),
        "command": " ".join(sys.argv),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def send_ntfy_notification(title: str, message: str, priority: str = "default", tags: str = "") -> None:
    ntfy_url = os.getenv("NTFY_URL", DEFAULT_NTFY_URL)
    timeout = get_env_int("CODEX_HOOK_TIMEOUT", 10)
    max_retry = max(1, get_env_int("CODEX_HOOK_RETRY", 3))
    headers = {
        "Title": title,
        "Priority": priority,
        "Markdown": "yes",
    }
    if tags:
        headers["Tags"] = tags

    payload = message.encode("utf-8")
    for retry_index in range(max_retry):
        try:
            req = request.Request(ntfy_url, data=payload, headers=headers, method="POST")
            with request.urlopen(req, timeout=timeout) as response:
                if response.status == 200:
                    return
        except Exception:
            pass
        if retry_index < max_retry - 1:
            time.sleep((retry_index + 1) * 2)


def notify_run_success(context: dict[str, str], ordered_results: list[dict[str, Any] | None]) -> None:
    completed_runs = [result["run_payload"] for result in ordered_results if result is not None]
    if not completed_runs:
        summary_line = "没有生成任何 run payload。"
    else:
        summary_line = f"完成 {len(completed_runs)} 个组合，最后一个 summary_file: {completed_runs[-1]['summary_file']}"
    message = (
        f"模拟任务已完成\n\n"
        f"🖥️ 服务器: {context['server_name']}\n"
        f"📁 工作目录: {context['cwd']}\n"
        f"🌿 Git分支: {context['git_branch']}\n"
        f"📌 命令: {context['command']}\n"
        f"📋 摘要: {summary_line}\n"
        f"⏰ 完成时间: {context['timestamp']}"
    )
    send_ntfy_notification("memory_simulator completed", message, priority="default", tags="white_check_mark,tada")


def notify_run_failure(context: dict[str, str], exc: BaseException) -> None:
    message = (
        f"模拟任务失败\n\n"
        f"🖥️ 服务器: {context['server_name']}\n"
        f"📁 工作目录: {context['cwd']}\n"
        f"🌿 Git分支: {context['git_branch']}\n"
        f"📌 命令: {context['command']}\n"
        f"💥 错误: {type(exc).__name__}: {exc}\n"
        f"⏰ 失败时间: {context['timestamp']}"
    )
    send_ntfy_notification("memory_simulator failed", message, priority="high", tags="x,warning")


@click.group()
def cli() -> None:
    return None


@cli.command("run")
@click.option("--input-file", default=DEFAULT_INPUT_FILE, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--fact-prompt-file",
    "fact_prompt_files",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    multiple=True,
    default=(DEFAULT_FACT_PROMPT_FILE,),
    show_default=True,
)
@click.option("--fact-prompt-name", default=None)
@click.option(
    "--update-prompt-file",
    "update_prompt_files",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    multiple=True,
    default=(DEFAULT_UPDATE_PROMPT_FILE,),
    show_default=True,
)
@click.option("--update-prompt-name", default=None)
@click.option(
    "--light-memory-config",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="light_memory 的 toml 配置文件路径。若指定，将自动推断 memory-api-base-url、llm-log-file、history-db-path、memory-api-label。",
)
@click.option("--memory-api-base-url", default=None, help="light_memory 服务 base url。未指定时优先从 --light-memory-config 推断，否则使用默认值。")
@click.option("--memory-api-label", default=None, help="结果页展示用的后端标签。未指定时优先从 --light-memory-config 推断，否则使用默认值。")
@click.option(
    "--llm-log-file",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="light_memory 对应的 mem0 llm jsonl 日志文件。未指定时优先从 --light-memory-config 推断，否则使用默认值。",
)
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--max-size", type=int, default=None, help="限制本次运行的 conversation 数。")
@click.option("--seed", type=int, default=None, help="当传入 --max-size 时，在前 20 倍范围内随机抽样使用的种子。")
@click.option("--max-rounds", type=int, default=5, show_default=True, help="每个 conversation 最多模拟多少轮。")
@click.option("--chunk-size", type=int, default=10, show_default=True, help="每多少条消息切成一轮并调用一次 memory/write。")
@click.option("--max-workers", type=int, default=4, show_default=True, help="单个组合内部 conversation 并发数。")
@click.option("--task-workers", type=int, default=4, show_default=True, help="fact prompt x update prompt 组合并发数。")
@click.option("--use-filp-prefix/--no-use-filp-prefix", default=True, show_default=True, help="是否使用原始数据里的 user_name / bot_name 作为消息前缀。")
@click.option(
    "--history-db-path",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="light_memory 的 history sqlite 路径，用于读取 memory_anchor_state。未指定时优先从 --light-memory-config 推断，否则使用默认值（None）。",
)
def run(
    input_file: Path,
    fact_prompt_files: tuple[Path, ...],
    fact_prompt_name: str | None,
    update_prompt_files: tuple[Path, ...],
    update_prompt_name: str | None,
    light_memory_config: Path | None,
    memory_api_base_url: str | None,
    memory_api_label: str | None,
    llm_log_file: Path | None,
    output_dir: Path,
    max_size: int | None,
    seed: int | None,
    max_rounds: int,
    chunk_size: int,
    max_workers: int,
    task_workers: int,
    use_filp_prefix: bool,
    history_db_path: Path | None,
) -> None:
    notification_context = build_notification_context()
    try:
        # 从 --light-memory-config 推断参数
        inferred: dict[str, Any] = {}
        light_memory_root_dir: Path | None = None
        if light_memory_config is not None:
            inferred = load_light_memory_config(light_memory_config)
            # 推断 light_memory 项目根目录：若 config 在 configs/ 子目录下，则根目录是 configs/ 的父目录
            if light_memory_config.parent.name == "configs":
                light_memory_root_dir = light_memory_config.parent.parent
            else:
                light_memory_root_dir = light_memory_config.parent

        effective_memory_api_base_url = memory_api_base_url or inferred.get("memory_api_base_url") or DEFAULT_MEMORY_API_BASE_URL
        effective_memory_api_label = memory_api_label or inferred.get("memory_api_label") or DEFAULT_MEMORY_API_LABEL
        effective_llm_log_file = llm_log_file or resolve_config_path(light_memory_root_dir, inferred.get("llm_log_file")) or DEFAULT_LLM_LOG_FILE
        effective_history_db_path = history_db_path or resolve_config_path(light_memory_root_dir, inferred.get("history_db_path"))

        if fact_prompt_name and len(fact_prompt_files) > 1:
            raise click.ClickException("--fact-prompt-name 只支持单个 --fact-prompt-file。")
        if update_prompt_name and len(update_prompt_files) > 1:
            raise click.ClickException("--update-prompt-name 只支持单个 --update-prompt-file。")
        if not looks_like_http_url(effective_memory_api_base_url):
            raise click.ClickException("--memory-api-base-url 必须是 http(s) url。")
        if chunk_size <= 0:
            raise click.ClickException("--chunk-size 必须大于 0。")

        simulation_cases = build_simulation_cases_from_raw_file(
            input_file,
            max_cases=max_size,
            max_rounds=max_rounds,
            window_size=chunk_size,
            use_filp_prefix=use_filp_prefix,
            seed=seed,
        )
        if not simulation_cases:
            raise click.ClickException("input_file 中没有可用的 simulation cases。")

        sample_row_limit = build_sample_row_limit(max_size)
        input_fingerprint = None
        if max_size is not None and sample_row_limit is not None:
            input_fingerprint = build_sampled_input_fingerprint(
                input_file,
                simulation_cases,
                max_cases=max_size,
                sample_row_limit=sample_row_limit,
                seed=seed,
            )

        effective_update_prompt_files: tuple[Path | None, ...] = update_prompt_files if update_prompt_files else (DEFAULT_UPDATE_PROMPT_FILE,)
        combos: list[tuple[Path, Path | None, int]] = []
        for fact_prompt_file in fact_prompt_files:
            for update_prompt_file in effective_update_prompt_files:
                combos.append((fact_prompt_file, update_prompt_file, len(combos)))

        def run_one(fact_prompt_file: Path, update_prompt_file: Path | None) -> dict[str, Any]:
            fact_spec = load_prompt_spec(fact_prompt_file, prompt_name=fact_prompt_name if len(fact_prompt_files) == 1 else None)
            update_spec = load_update_prompt_spec(update_prompt_file, update_prompt_name if len(effective_update_prompt_files) == 1 else None)
            run_payload = run_memory_api_simulation_cases(
                simulation_cases=simulation_cases,
                input_file=input_file,
                input_fingerprint=input_fingerprint,
                fact_prompt_file=fact_prompt_file,
                fact_prompt_spec=fact_spec,
                update_prompt_file=update_prompt_file,
                update_prompt_spec=update_spec,
                model_name=effective_memory_api_label,
                output_dir=output_dir,
                memory_api_base_url=effective_memory_api_base_url,
                llm_log_file=effective_llm_log_file,
                max_workers=max_workers,
                sample_seed=seed,
                sample_row_limit=sample_row_limit,
                history_db_path=effective_history_db_path,
            )
            return {"run_payload": run_payload}

        task_workers = max(1, min(task_workers, len(combos) or 1))
        ordered_results: list[dict[str, Any] | None] = [None] * len(combos)
        if task_workers == 1:
            for fact_prompt_file, update_prompt_file, combo_index in combos:
                ordered_results[combo_index] = run_one(fact_prompt_file, update_prompt_file)
        else:
            with ThreadPoolExecutor(max_workers=task_workers) as executor:
                future_map = {
                    executor.submit(run_one, fact_prompt_file, update_prompt_file): combo_index
                    for fact_prompt_file, update_prompt_file, combo_index in combos
                }
                for future in as_completed(future_map):
                    ordered_results[future_map[future]] = future.result()

        for result in ordered_results:
            if result is None:
                continue
            run_payload = result["run_payload"]
            click.echo(f"Run completed: {run_payload['summary_file']}")
            click.echo(f"total_case_count = {run_payload['total_case_count']}")
            click.echo(f"scheduled_count = {run_payload['scheduled_count']}")
            click.echo(f"written_round_count = {run_payload['written_round_count']}")
            click.echo(f"skipped_count = {run_payload['skipped_count']}")
            click.echo(f"error_count = {run_payload['error_count']}")

        notify_run_success(notification_context, ordered_results)
    except BaseException as exc:
        notify_run_failure(build_notification_context(), exc)
        raise


if __name__ == "__main__":
    cli()
