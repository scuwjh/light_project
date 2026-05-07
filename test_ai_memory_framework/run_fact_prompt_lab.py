from __future__ import annotations

import json
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import click

from src.experiment_protocol.io import write_json
from src.fact_prompt_lab.prepare_cases import build_fact_cases_from_prepared_bundle
from src.fact_prompt_lab.runner import (
    build_debug_response_fn,
    load_prompt_spec,
    resolve_openai_model_name,
    run_fact_cases_with_response_fn,
    run_openai_fact_cases,
)
from src.shared_env import load_root_env


DEFAULT_OUTPUT_DIR = Path("outputs/prompt_lab")
DEFAULT_PROMPT_FILE = Path("prompts/fact_lab/mem0_user_official.txt")
DEFAULT_MODEL_NAME = "gpt-4o-mini"
DEFAULT_INGEST_MODE = "pair_slice"


load_root_env()


def maybe_shuffle_cases(fact_cases: list[dict], shuffle_seed: int | None) -> list[dict]:
    if shuffle_seed is None:
        return fact_cases
    shuffled = list(fact_cases)
    random.Random(shuffle_seed).shuffle(shuffled)
    return shuffled


def maybe_shuffle_bundle_cases(bundle: dict, shuffle_seed: int | None) -> dict:
    if shuffle_seed is None:
        return bundle
    shuffled_bundle = dict(bundle)
    shuffled_bundle["cases"] = maybe_shuffle_cases(list(bundle.get("cases", [])), shuffle_seed)
    return shuffled_bundle


@click.group()
def cli() -> None:
    return None


@cli.command("prepare-cases")
@click.option("--prepared-file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output-dir", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--prepared-name", default="fact_cases.json", show_default=True)
@click.option("--ingest-mode", type=click.Choice(["pair_slice", "window_10"]), default=DEFAULT_INGEST_MODE, show_default=True)
@click.option("--max-cases", type=int, default=None)
@click.option("--max-size", type=int, default=None, help="限制本次 prepare 生成的 fact case 数量。")
@click.option("--shuffle-seed", type=int, default=74751, show_default=True, help="在应用 --max-size 之前先用固定随机种子打散 conversation 顺序。")
def prepare_cases(
    prepared_file: Path,
    output_dir: Path,
    prepared_name: str,
    ingest_mode: str,
    max_cases: int | None,
    max_size: int | None,
    shuffle_seed: int | None,
) -> None:
    limit = max_size if max_size is not None else max_cases
    bundle = maybe_shuffle_bundle_cases(json.loads(prepared_file.read_text(encoding="utf-8")), shuffle_seed)
    fact_cases = build_fact_cases_from_prepared_bundle(bundle, ingest_mode=ingest_mode, max_cases=None)
    fact_cases = maybe_shuffle_cases([case.model_dump(mode="json") for case in fact_cases], shuffle_seed)
    if limit is not None:
        fact_cases = fact_cases[:limit]
    payload = {
        "source_prepared_file": prepared_file.as_posix(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ingest_mode": ingest_mode,
        "fact_cases": fact_cases,
    }
    target = output_dir / prepared_name
    write_json(target, payload)
    click.echo(f"Prepared fact cases: {target}")
    click.echo(f"fact_case_count = {len(fact_cases)}")


@cli.command("run")
@click.option("--fact-cases-file", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--prompt-file",
    "prompt_files",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    multiple=True,
    default=(DEFAULT_PROMPT_FILE,),
    show_default=True,
)
@click.option("--prompt-name", default=None)
@click.option("--model-name", "model_names", multiple=True, default=(DEFAULT_MODEL_NAME,), show_default=True)
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--max-cases", type=int, default=None)
@click.option("--max-size", type=int, default=None, help="限制本次 run 实际处理的 fact case 数量。")
@click.option("--shuffle-seed", type=int, default=74751, show_default=True, help="在应用 --max-size 之前先用固定随机种子打散全量 fact cases。")
@click.option("--max-workers", type=int, default=10, show_default=True, help="单个 prompt x model 组合内部的 case 并发数。")
@click.option("--task-workers", type=int, default=4, show_default=True, help="prompt x model 组合任务并发数。")
@click.option("--local-vllm-endpoint", default="", help="本地 vLLM OpenAI 兼容 endpoint；传入后会自动从 /v1/models 解析模型名。")
@click.option("--debug", is_flag=True, help="只打印额外调试信息，不改变主逻辑。")
def run(
    fact_cases_file: Path,
    prompt_files: tuple[Path, ...],
    prompt_name: str | None,
    model_names: tuple[str, ...],
    output_dir: Path,
    max_cases: int | None,
    max_size: int | None,
    shuffle_seed: int | None,
    max_workers: int,
    task_workers: int,
    local_vllm_endpoint: str,
    debug: bool,
) -> None:
    if prompt_name and len(prompt_files) > 1:
        raise click.ClickException("--prompt-name 只支持单个 --prompt-file 的场景。")

    payload = json.loads(fact_cases_file.read_text(encoding="utf-8"))
    fact_cases = maybe_shuffle_cases(list(payload.get("fact_cases", [])), shuffle_seed)
    limit = max_size if max_size is not None else max_cases
    if limit is not None:
        fact_cases = fact_cases[:limit]

    effective_model_names: tuple[str, ...] = model_names
    normalized_local_vllm_endpoint = local_vllm_endpoint.strip()
    if normalized_local_vllm_endpoint:
        resolved_model_name = resolve_openai_model_name(base_url=normalized_local_vllm_endpoint)
        effective_model_names = (resolved_model_name,)
        click.echo(f"Resolved local vLLM model: {resolved_model_name}")

    combos: list[tuple[Path, str, int]] = []
    for prompt_file in prompt_files:
        for model_name in effective_model_names:
            combos.append((prompt_file, model_name, len(combos)))

    def run_one(prompt_file: Path, model_name: str, progress_position: int) -> dict[str, object]:
        effective_prompt_name = prompt_name if len(prompt_files) == 1 else None
        prompt_spec = load_prompt_spec(prompt_file, prompt_name=effective_prompt_name)
        if debug:
            run_payload = run_fact_cases_with_response_fn(
                fact_cases=fact_cases,
                fact_cases_file=fact_cases_file,
                prompt_file=prompt_file,
                prompt_spec=prompt_spec,
                model_name=model_name,
                output_dir=output_dir,
                llm_response_fn=build_debug_response_fn(),
                max_workers=max_workers,
                progress_position=progress_position,
            )
        else:
            run_payload = run_openai_fact_cases(
                fact_cases=fact_cases,
                fact_cases_file=fact_cases_file,
                prompt_file=prompt_file,
                prompt_spec=prompt_spec,
                model_name=model_name,
                output_dir=output_dir,
                max_workers=max_workers,
                progress_position=progress_position,
                openai_base_url=normalized_local_vllm_endpoint or None,
            )
        return {"prompt_file": prompt_file, "model_name": model_name, "run_payload": run_payload}

    task_workers = max(1, min(task_workers, len(combos) or 1))
    ordered_results: list[dict[str, object] | None] = [None] * len(combos)
    if task_workers == 1:
        for prompt_file, model_name, combo_index in combos:
            ordered_results[combo_index] = run_one(prompt_file, model_name, combo_index)
    else:
        with ThreadPoolExecutor(max_workers=task_workers) as executor:
            future_map = {
                executor.submit(run_one, prompt_file, model_name, combo_index): combo_index
                for prompt_file, model_name, combo_index in combos
            }
            for future in as_completed(future_map):
                ordered_results[future_map[future]] = future.result()

    for result in ordered_results:
        if result is None:
            continue
        run_payload = result["run_payload"]
        assert isinstance(run_payload, dict)
        if debug:
            click.echo(f"run_key={run_payload['run_key']}")
            click.echo(f"results_file={run_payload['results_file']}")
            click.echo(f"summary_file={run_payload['summary_file']}")
        click.echo(f"Run completed: {run_payload['summary_file']}")
        click.echo(f"total_case_count = {run_payload['total_case_count']}")
        click.echo(f"scheduled_count = {run_payload['scheduled_count']}")
        click.echo(f"written_count = {run_payload['written_count']}")
        click.echo(f"skipped_count = {run_payload['skipped_count']}")
        click.echo(f"error_count = {run_payload['error_count']}")


if __name__ == "__main__":
    cli()
