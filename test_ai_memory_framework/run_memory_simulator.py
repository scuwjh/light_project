from __future__ import annotations

import hashlib
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import click

from src.experiment_protocol.ids import build_conversation_id
from src.fact_prompt_lab.runner import load_prompt_spec
from src.fact_prompt_lab.runner import resolve_openai_model_name
from src.memory_simulator.runner import (
    build_debug_embedding_fn,
    build_debug_fact_response_fn,
    build_debug_update_response_fn,
    load_update_prompt_spec,
    run_openai_simulation_cases,
    run_simulation_cases_with_response_fns,
)
from src.memory_simulator.schema import SimulationCase, SimulationRound
from src.shared_env import load_root_env


DEFAULT_INPUT_FILE = Path("data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl")
DEFAULT_OUTPUT_DIR = Path("outputs/memory_simulator")
DEFAULT_FACT_PROMPT_FILE = Path("prompts/fact_lab/v2.2.txt")
DEFAULT_UPDATE_PROMPT_FILE = Path("prompts/update_lab/mem0_official_update.txt")
DEFAULT_MODEL_NAME = "gpt-4o-mini"
DEFAULT_WINDOW_SIZE = 20
DEFAULT_SAMPLE_SCOPE_MULTIPLIER = 20


load_root_env()


def build_result_model_name(model_name: str, *, enable_think: bool) -> str:
    normalized = str(model_name).strip()
    if not enable_think or not normalized:
        return normalized
    return normalized if normalized.endswith("__think") else f"{normalized}__think"


def resolve_input_data_source(input_file: Path) -> str:
    normalized_name = input_file.name.strip().lower()
    if "accursh" in normalized_name:
        return "accursh"
    if "hibae" in normalized_name:
        return "hibae"
    if "chaiting" in normalized_name:
        return "chaiting"
    raise click.ClickException("无法识别 input_file 数据格式；文件名必须包含 accursh、hibae 或 chaiting。")


def looks_like_http_url(value: str) -> bool:
    normalized = str(value).strip().lower()
    return normalized.startswith("http://") or normalized.startswith("https://")


def compact_text(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().splitlines()).strip()


def extract_bot_prompt_from_system_prompt(system_prompt: str | None) -> str | None:
    normalized = str(system_prompt or "").strip()
    if not normalized:
        return None
    body = normalized
    system_marker = "<|im_start|>system"
    end_marker = "<|im_end|>"
    if system_marker in body:
        body = body.split(system_marker, 1)[1]
    if end_marker in body:
        body = body.split(end_marker, 1)[0]
    cleaned = compact_text(body)
    return cleaned or None


def unwrap_message_text(raw_message: dict[str, Any]) -> str:
    text = raw_message.get("text")
    if text is not None:
        return compact_text(str(text))
    content = raw_message.get("content")
    if not isinstance(content, str):
        return ""
    stripped = content.strip()
    if not stripped:
        return ""
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return compact_text(stripped)
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return compact_text(stripped)
    for key in ("content", "text"):
        value = payload.get(key)
        if value is not None:
            return compact_text(str(value))
    return compact_text(stripped)


def normalize_raw_message(raw_message: dict[str, Any], message_index: int) -> dict[str, Any] | None:
    content = unwrap_message_text(raw_message)
    if not content:
        return None
    identify = str(raw_message.get("identify") or "").strip().lower()
    role = "assistant"
    if raw_message.get("from_user") is True or identify == "user":
        role = "user"
    return {
        "idx": message_index,
        "role": role,
        "content": content,
        "ts_ms": raw_message.get("ts_ms", raw_message.get("send_time")),
    }


def normalize_accursh_message(
    raw_message: dict[str, Any],
    message_index: int,
    *,
    user_id: str,
    bot_id: str,
) -> dict[str, Any] | None:
    content = unwrap_message_text(raw_message)
    if not content:
        return None
    sender_id = str(raw_message.get("sender_id") or "").strip()
    if sender_id == user_id:
        role = "user"
    elif sender_id == bot_id:
        role = "assistant"
    else:
        return None
    return {
        "idx": message_index,
        "role": role,
        "content": content,
        "ts_ms": raw_message.get("ts_ms", raw_message.get("created_at")),
    }


def merge_consecutive_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for message in messages:
        if not merged or merged[-1]["role"] != message["role"]:
            merged.append(dict(message))
            continue
        merged[-1]["content"] = f'{merged[-1]["content"]}\n\n{message["content"]}'.strip()
        merged[-1]["end_idx"] = message["idx"]
        merged[-1]["end_ts_ms"] = message.get("ts_ms")
    for item in merged:
        item.setdefault("end_idx", item["idx"])
        item.setdefault("end_ts_ms", item.get("ts_ms"))
    return merged


def build_msc_prompt(
    messages: list[dict[str, str]],
    *,
    user_prefix: str,
    assistant_prefix: str,
    use_filp_prefix: bool,
) -> str:
    lines: list[str] = []
    for message in messages:
        role = str(message.get("role") or "").strip()
        content = str(message.get("content") or "").strip()
        if not role or not content:
            continue
        if use_filp_prefix:
            prefix = user_prefix if role == "user" else assistant_prefix if role == "assistant" else role
        else:
            prefix = role
        lines.append(f"{prefix}: {content}")
    return "\n".join(lines).strip()


def build_sample_row_limit(max_cases: int | None) -> int | None:
    if max_cases is None:
        return None
    return max_cases * DEFAULT_SAMPLE_SCOPE_MULTIPLIER


def sample_simulation_cases(
    simulation_cases: list[SimulationCase],
    *,
    max_cases: int | None,
    seed: int | None,
) -> list[SimulationCase]:
    if max_cases is None or len(simulation_cases) <= max_cases:
        return simulation_cases
    sampled_indexes = sorted(random.Random(seed).sample(range(len(simulation_cases)), k=max_cases))
    return [simulation_cases[index] for index in sampled_indexes]


def build_sampled_input_fingerprint(
    input_file: Path,
    simulation_cases: list[SimulationCase],
    *,
    max_cases: int,
    sample_row_limit: int,
    seed: int | None,
) -> str:
    stat = input_file.stat()
    digest = hashlib.md5()
    digest.update(input_file.as_posix().encode("utf-8"))
    digest.update(str(stat.st_size).encode("utf-8"))
    digest.update(str(stat.st_mtime_ns).encode("utf-8"))
    digest.update(str(max_cases).encode("utf-8"))
    digest.update(str(sample_row_limit).encode("utf-8"))
    digest.update(str(seed).encode("utf-8"))
    for case in simulation_cases:
        digest.update(case.case_id.encode("utf-8"))
        digest.update(case.conversation_id.encode("utf-8"))
        digest.update(str(case.source_row_index).encode("utf-8"))
        digest.update(case.ingest_mode.encode("utf-8"))
        for round_item in case.rounds:
            digest.update(str(round_item.round_index).encode("utf-8"))
            digest.update(round_item.input_text.encode("utf-8"))
    return digest.hexdigest()


# 这里直接从原始 jsonl 构造 simulator 输入，避免再绕 prepared bundle 那条中间链路。
def build_simulation_cases_from_chaiting_file(
    input_file: Path,
    *,
    max_cases: int | None,
    max_rounds: int,
    window_size: int,
    use_filp_prefix: bool,
    seed: int | None,
) -> list[SimulationCase]:
    simulation_cases: list[SimulationCase] = []
    sample_row_limit = build_sample_row_limit(max_cases)
    with input_file.open("r", encoding="utf-8") as handle:
        for row_index, line in enumerate(handle, start=1):
            if sample_row_limit is not None and row_index > sample_row_limit:
                break
            stripped = line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            raw_messages = list(payload.get("messages") or payload.get("conversation") or [])
            normalized_messages: list[dict[str, Any]] = []
            for message_index, raw_message in enumerate(raw_messages, start=1):
                normalized_message = normalize_raw_message(raw_message, message_index)
                if normalized_message is not None:
                    normalized_messages.append(normalized_message)
            merged_messages = merge_consecutive_messages(normalized_messages)
            if not merged_messages:
                continue
            user_prefix = str(payload.get("user_name") or "user").strip() or "user"
            assistant_prefix = str(payload.get("bot_name") or "assistant").strip() or "assistant"
            rounds: list[SimulationRound] = []
            for start in range(0, len(merged_messages), window_size):
                round_messages = [
                    {"role": item["role"], "content": item["content"]}
                    for item in merged_messages[start : start + window_size]
                    if str(item.get("role") or "").strip() and str(item.get("content") or "").strip()
                ]
                if not round_messages:
                    continue
                input_text = build_msc_prompt(
                    round_messages,
                    user_prefix=user_prefix,
                    assistant_prefix=assistant_prefix,
                    use_filp_prefix=use_filp_prefix,
                )
                if not input_text:
                    continue
                rounds.append(
                    SimulationRound(
                        round_index=len(rounds) + 1,
                        messages=round_messages,
                        input_text=input_text,
                    )
                )
                if len(rounds) >= max_rounds:
                    break
            if not rounds:
                continue
            user_id = str(payload.get("user_id") or "")
            bot_id = str(payload.get("bot_id") or row_index)
            conversation_id = build_conversation_id(user_id, bot_id)
            simulation_cases.append(
                SimulationCase(
                    case_id=conversation_id,
                    conversation_id=conversation_id,
                    source_row_index=row_index,
                    ingest_mode=f"window_{window_size}",
                    window_size=window_size,
                    user_id=user_id or None,
                    bot_id=bot_id or None,
                    user_name=user_prefix,
                    assistant_name=assistant_prefix,
                    bot_prompt=extract_bot_prompt_from_system_prompt(payload.get("system_prompt")),
                    rounds=rounds,
                )
            )
    return sample_simulation_cases(simulation_cases, max_cases=max_cases, seed=seed)


def build_simulation_cases_from_accursh_file(
    input_file: Path,
    *,
    max_cases: int | None,
    max_rounds: int,
    window_size: int,
    seed: int | None,
) -> list[SimulationCase]:
    """从 accursh 原始 jsonl 构造 simulator 输入。

    accursh 数据没有显式的角色前缀，也没有 `identify` 字段；这里直接用
    `sender_id == user_id / bot_id` 判角色，并把 prompt 前缀固定成
    `user / assistant`，保证后续 simulator 的输入稳定一致。
    """
    simulation_cases: list[SimulationCase] = []
    sample_row_limit = build_sample_row_limit(max_cases)
    with input_file.open("r", encoding="utf-8") as handle:
        for row_index, line in enumerate(handle, start=1):
            if sample_row_limit is not None and row_index > sample_row_limit:
                break
            stripped = line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            user_id = str(payload.get("user_id") or "").strip()
            bot_id = str(payload.get("bot_id") or "").strip()
            raw_messages = list(payload.get("messages") or [])
            normalized_messages: list[dict[str, Any]] = []
            for message_index, raw_message in enumerate(raw_messages, start=1):
                normalized_message = normalize_accursh_message(
                    raw_message,
                    message_index,
                    user_id=user_id,
                    bot_id=bot_id,
                )
                if normalized_message is not None:
                    normalized_messages.append(normalized_message)
            merged_messages = merge_consecutive_messages(normalized_messages)
            if not merged_messages:
                continue
            rounds: list[SimulationRound] = []
            for start in range(0, len(merged_messages), window_size):
                round_messages = [
                    {"role": item["role"], "content": item["content"]}
                    for item in merged_messages[start : start + window_size]
                    if str(item.get("role") or "").strip() and str(item.get("content") or "").strip()
                ]
                if not round_messages:
                    continue
                input_text = build_msc_prompt(
                    round_messages,
                    user_prefix="user",
                    assistant_prefix="assistant",
                    use_filp_prefix=True,
                )
                if not input_text:
                    continue
                rounds.append(
                    SimulationRound(
                        round_index=len(rounds) + 1,
                        messages=round_messages,
                        input_text=input_text,
                    )
                )
                if len(rounds) >= max_rounds:
                    break
            if not rounds:
                continue
            chat_id = str(payload.get("chat_id") or "").strip()
            conversation_id = f"accursh_{chat_id}" if chat_id else build_conversation_id(user_id or str(row_index), bot_id or str(row_index))
            simulation_cases.append(
                SimulationCase(
                    case_id=conversation_id,
                    conversation_id=conversation_id,
                    source_row_index=row_index,
                    ingest_mode=f"window_{window_size}",
                    window_size=window_size,
                    user_id=user_id or None,
                    bot_id=bot_id or None,
                    user_name="user",
                    assistant_name="assistant",
                    rounds=rounds,
                )
            )
    return sample_simulation_cases(simulation_cases, max_cases=max_cases, seed=seed)


def build_simulation_cases_from_hibae_file(
    input_file: Path,
    *,
    max_cases: int | None,
    max_rounds: int,
    window_size: int,
    use_filp_prefix: bool,
    seed: int | None,
) -> list[SimulationCase]:
    """从 hibae_chat_records 原始 jsonl 构造 simulator 输入。

    hibae 数据每行是 `info + conversation[]` 结构；消息层已经有 `from_user`
    和 `text` 字段，所以这里直接沿用 chaiting 的标准归一化流程，不额外引入
    新的旁路解析逻辑。
    """
    simulation_cases: list[SimulationCase] = []
    sample_row_limit = build_sample_row_limit(max_cases)
    with input_file.open("r", encoding="utf-8") as handle:
        for row_index, line in enumerate(handle, start=1):
            if sample_row_limit is not None and row_index > sample_row_limit:
                break
            stripped = line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
            raw_messages = list(payload.get("conversation") or [])
            normalized_messages: list[dict[str, Any]] = []
            for message_index, raw_message in enumerate(raw_messages, start=1):
                normalized_message = normalize_raw_message(raw_message, message_index)
                if normalized_message is not None:
                    normalized_messages.append(normalized_message)
            merged_messages = merge_consecutive_messages(normalized_messages)
            if not merged_messages:
                continue
            user_prefix = "user"
            assistant_prefix = str(info.get("bot_name") or "assistant").strip() or "assistant"
            rounds: list[SimulationRound] = []
            for start in range(0, len(merged_messages), window_size):
                round_messages = [
                    {"role": item["role"], "content": item["content"]}
                    for item in merged_messages[start : start + window_size]
                    if str(item.get("role") or "").strip() and str(item.get("content") or "").strip()
                ]
                if not round_messages:
                    continue
                input_text = build_msc_prompt(
                    round_messages,
                    user_prefix=user_prefix,
                    assistant_prefix=assistant_prefix,
                    use_filp_prefix=use_filp_prefix,
                )
                if not input_text:
                    continue
                rounds.append(
                    SimulationRound(
                        round_index=len(rounds) + 1,
                        messages=round_messages,
                        input_text=input_text,
                    )
                )
                if len(rounds) >= max_rounds:
                    break
            if not rounds:
                continue
            user_id = str(info.get("user_id") or "").strip()
            bot_id = str(info.get("bot_name") or "hibae").strip() or "hibae"
            # 用户决策点：hibae 是新整理出来的正式输入文件，这里直接接入原有正式入口，不单独开临时适配脚本。
            conversation_id = build_conversation_id(user_id or str(row_index), bot_id)
            simulation_cases.append(
                SimulationCase(
                    case_id=conversation_id,
                    conversation_id=conversation_id,
                    source_row_index=row_index,
                    ingest_mode=f"window_{window_size}",
                    window_size=window_size,
                    user_id=user_id or None,
                    bot_id=bot_id,
                    user_name=user_prefix,
                    assistant_name=assistant_prefix,
                    rounds=rounds,
                )
            )
    return sample_simulation_cases(simulation_cases, max_cases=max_cases, seed=seed)


def build_simulation_cases_from_raw_file(
    input_file: Path,
    *,
    max_cases: int | None,
    max_rounds: int,
    window_size: int,
    use_filp_prefix: bool,
    seed: int | None,
) -> list[SimulationCase]:
    data_source = resolve_input_data_source(input_file)
    if data_source == "accursh":
        return build_simulation_cases_from_accursh_file(
            input_file,
            max_cases=max_cases,
            max_rounds=max_rounds,
            window_size=window_size,
            seed=seed,
        )
    if data_source == "hibae":
        return build_simulation_cases_from_hibae_file(
            input_file,
            max_cases=max_cases,
            max_rounds=max_rounds,
            window_size=window_size,
            use_filp_prefix=use_filp_prefix,
            seed=seed,
        )
    if data_source == "chaiting":
        return build_simulation_cases_from_chaiting_file(
            input_file,
            max_cases=max_cases,
            max_rounds=max_rounds,
            window_size=window_size,
            use_filp_prefix=use_filp_prefix,
            seed=seed,
        )
    raise AssertionError(f"未覆盖的数据源: {data_source}")


@click.group()
def cli() -> None:
    return None


@cli.command("run")
@click.option("--input-file", default=DEFAULT_INPUT_FILE, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--fact-prompt-file", "fact_prompt_files", type=click.Path(exists=True, dir_okay=False, path_type=Path), multiple=True, default=(DEFAULT_FACT_PROMPT_FILE,), show_default=True)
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
@click.option("--model-name", "model_names", multiple=True, default=(DEFAULT_MODEL_NAME,), show_default=True)
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--max-size", type=int, default=None, help="限制本次运行的 conversation 数。")
@click.option("--seed", type=int, default=None, help="当传入 --max-size 时，在前 20 倍范围内随机抽样使用的种子。")
@click.option("--max-rounds", type=int, default=5, show_default=True, help="每个 conversation 最多模拟多少轮。")
@click.option("--max-workers", type=int, default=4, show_default=True, help="单个组合内部 conversation 并发数。")
@click.option("--task-workers", type=int, default=4, show_default=True, help="fact prompt x update prompt x model 组合并发数。")
@click.option(
    "--llm-channel",
    type=click.Choice(["local", "new_api", "aliyun", "novita"], case_sensitive=False),
    default="local",
    show_default=True,
    help="选择 LLM 渠道：local 走 --model-name 里传入的 vLLM endpoint，new_api 走固定 new_api 服务，aliyun 走百炼，novita 走 Novita。",
)
@click.option("--enable-think/--disable-think", default=False, show_default=True, help="本地 vLLM 时透传 chat_template_kwargs.enable_thinking；百炼兼容模式时透传 extra_body.enable_thinking。")
@click.option("--use-filp-prefix/--no-use-filp-prefix", default=True, show_default=True, help="是否使用原始数据里的 user_name / bot_name 作为消息前缀。")
@click.option("--debug", is_flag=True, help="使用本地 debug 逻辑，不访问真实 LLM 或 embedding 服务。")
def run(
    input_file: Path,
    fact_prompt_files: tuple[Path, ...],
    fact_prompt_name: str | None,
    update_prompt_files: tuple[Path, ...],
    update_prompt_name: str | None,
    model_names: tuple[str, ...],
    output_dir: Path,
    max_size: int | None,
    seed: int | None,
    max_rounds: int,
    max_workers: int,
    task_workers: int,
    llm_channel: str,
    enable_think: bool,
    use_filp_prefix: bool,
    debug: bool,
) -> None:
    """运行 memory simulator 主入口。

    这个入口现在直接读取原始对话 jsonl，不再依赖 prepared bundle。
    它负责先把原始数据切成 simulation cases，再按 fact prompt / update
    prompt / model 的组合调度下游执行链。

    Args:
        input_file: 原始对话 jsonl 文件，每行一条完整对话。
        fact_prompt_files: fact 提取 prompt 文件列表，可交叉运行。
        fact_prompt_name: 单 prompt 场景下可覆盖展示名。
        update_prompt_files: update prompt 文件列表；为空时走默认 update prompt。
        update_prompt_name: 单 update prompt 场景下可覆盖展示名。
        model_names: 请求模型名列表；local 渠道下也支持直接传 endpoint。
        output_dir: 结果输出目录。
        max_size: 最多处理多少个 conversation。
        seed: 当 max_size 生效时，控制前 20 倍范围内的随机抽样结果。
        max_rounds: 每个 conversation 最多切多少轮。
        max_workers: 单个组合内部的 conversation 并发数。
        task_workers: fact/update/model 组合层并发数。
        llm_channel: LLM 渠道选择；local/new_api/aliyun/novita 四选一。
        enable_think: 是否透传 reasoning 开关给兼容接口。
        use_filp_prefix: 是否使用原始 user_name / bot_name 作为消息前缀。
        debug: 是否改用本地 debug response 和 embedding 逻辑。
    """
    if fact_prompt_name and len(fact_prompt_files) > 1:
        raise click.ClickException("--fact-prompt-name 只支持单个 --fact-prompt-file。")
    if update_prompt_name and len(update_prompt_files) > 1:
        raise click.ClickException("--update-prompt-name 只支持单个 --update-prompt-file。")
    simulation_cases = build_simulation_cases_from_raw_file(
        input_file,
        max_cases=max_size,
        max_rounds=max_rounds,
        window_size=DEFAULT_WINDOW_SIZE,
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
    normalized_llm_channel = str(llm_channel).strip().lower()
    llm_targets: list[dict[str, Any]] = []
    if normalized_llm_channel == "local":
        local_specs = model_names or (DEFAULT_MODEL_NAME,)
        for item in local_specs:
            endpoint = str(item).strip()
            if not looks_like_http_url(endpoint):
                raise click.ClickException("开启 --llm-channel local 时，--model-name 必须直接传入 vllm endpoint，例如 http://192.168.12.229:8000/v1 。")
            resolved_model_name = resolve_openai_model_name(base_url=endpoint)
            click.echo(f"Resolved local channel model: {resolved_model_name} @ {endpoint}")
            llm_targets.append(
                {
                    "request_model_name": resolved_model_name,
                    "result_model_name": build_result_model_name(resolved_model_name, enable_think=enable_think),
                    "openai_base_url": endpoint,
                    "openai_api_key_override": None,
                    "allow_chat_template_kwargs": True,
                    "allow_extra_body_enable_thinking": False,
                }
            )
    elif normalized_llm_channel == "new_api":
        effective_openai_api_key_override = os.environ.get("LOCAL_NEW_API_KEY", "").strip()
        if not effective_openai_api_key_override:
            raise click.ClickException("开启 --llm-channel new_api 时缺少 LOCAL_NEW_API_KEY。")
        for model_name in model_names:
            llm_targets.append(
                {
                    "request_model_name": model_name,
                    "result_model_name": build_result_model_name(model_name, enable_think=enable_think),
                    "openai_base_url": "http://192.168.12.226:7000/v1",
                    "openai_api_key_override": effective_openai_api_key_override,
                    "allow_chat_template_kwargs": False,
                    "allow_extra_body_enable_thinking": False,
                }
            )
    elif normalized_llm_channel == "aliyun":
        effective_openai_api_key_override = os.environ.get("DASHSCOPE_API_KEY", "").strip()
        if not effective_openai_api_key_override:
            raise click.ClickException("开启 --llm-channel aliyun 时缺少 DASHSCOPE_API_KEY。")
        for model_name in model_names:
            llm_targets.append(
                {
                    "request_model_name": model_name,
                    "result_model_name": build_result_model_name(model_name, enable_think=enable_think),
                    "openai_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    "openai_api_key_override": effective_openai_api_key_override,
                    "allow_chat_template_kwargs": False,
                    "allow_extra_body_enable_thinking": True,
                }
            )
    elif normalized_llm_channel == "novita":
        effective_openai_api_key_override = os.environ.get("NOVITA_API_KEY", "").strip()
        if not effective_openai_api_key_override:
            raise click.ClickException("开启 --llm-channel novita 时缺少 NOVITA_API_KEY。")
        for model_name in model_names:
            llm_targets.append(
                {
                    "request_model_name": model_name,
                    "result_model_name": build_result_model_name(model_name, enable_think=enable_think),
                    "openai_base_url": "https://api.novita.ai/openai",
                    "openai_api_key_override": effective_openai_api_key_override,
                    "allow_chat_template_kwargs": False,
                    "allow_extra_body_enable_thinking": False,
                }
            )

    combos: list[tuple[Path, Path | None, dict[str, Any], int]] = []
    for fact_prompt_file in fact_prompt_files:
        for update_prompt_file in effective_update_prompt_files:
            for llm_target in llm_targets:
                combos.append(
                    (
                        fact_prompt_file,
                        update_prompt_file,
                        llm_target,
                        len(combos),
                    )
                )

    def run_one(
        fact_prompt_file: Path,
        update_prompt_file: Path | None,
        llm_target: dict[str, Any],
    ) -> dict[str, object]:
        fact_spec = load_prompt_spec(fact_prompt_file, prompt_name=fact_prompt_name if len(fact_prompt_files) == 1 else None)
        update_spec = load_update_prompt_spec(update_prompt_file, update_prompt_name if len(effective_update_prompt_files) == 1 else None)
        request_model_name = str(llm_target["request_model_name"])
        result_model_name = str(llm_target["result_model_name"])
        if debug:
            run_payload = run_simulation_cases_with_response_fns(
                simulation_cases=simulation_cases,
                input_file=input_file,
                fact_prompt_file=fact_prompt_file,
                fact_prompt_spec=fact_spec,
                update_prompt_file=update_prompt_file,
                update_prompt_spec=update_spec,
                model_name=result_model_name,
                output_dir=output_dir,
                fact_response_fn=build_debug_fact_response_fn(),
                update_response_fn=build_debug_update_response_fn(),
                embedding_fn=build_debug_embedding_fn(),
                max_workers=max_workers,
                input_fingerprint=input_fingerprint,
                sample_seed=seed,
                sample_row_limit=sample_row_limit,
            )
        else:
            run_payload = run_openai_simulation_cases(
                simulation_cases=simulation_cases,
                input_file=input_file,
                fact_prompt_file=fact_prompt_file,
                fact_prompt_spec=fact_spec,
                update_prompt_file=update_prompt_file,
                update_prompt_spec=update_spec,
                model_name=request_model_name,
                result_model_name=result_model_name,
                output_dir=output_dir,
                max_workers=max_workers,
                openai_base_url=str(llm_target["openai_base_url"]) or None,
                openai_api_key_override=llm_target["openai_api_key_override"],
                allow_chat_template_kwargs=bool(llm_target["allow_chat_template_kwargs"]),
                allow_extra_body_enable_thinking=bool(llm_target["allow_extra_body_enable_thinking"]),
                enable_think=enable_think,
                input_fingerprint=input_fingerprint,
                sample_seed=seed,
                sample_row_limit=sample_row_limit,
            )
        return {"run_payload": run_payload}

    task_workers = max(1, min(task_workers, len(combos) or 1))
    ordered_results: list[dict[str, object] | None] = [None] * len(combos)
    if task_workers == 1:
        for fact_prompt_file, update_prompt_file, llm_target, combo_index in combos:
            ordered_results[combo_index] = run_one(fact_prompt_file, update_prompt_file, llm_target)
    else:
        with ThreadPoolExecutor(max_workers=task_workers) as executor:
            future_map = {
                executor.submit(run_one, fact_prompt_file, update_prompt_file, llm_target): combo_index
                for fact_prompt_file, update_prompt_file, llm_target, combo_index in combos
            }
            for future in as_completed(future_map):
                ordered_results[future_map[future]] = future.result()

    for result in ordered_results:
        if result is None:
            continue
        run_payload = result["run_payload"]
        assert isinstance(run_payload, dict)
        click.echo(f"Run completed: {run_payload['summary_file']}")
        click.echo(f"total_case_count = {run_payload['total_case_count']}")
        click.echo(f"scheduled_count = {run_payload['scheduled_count']}")
        click.echo(f"written_round_count = {run_payload['written_round_count']}")
        click.echo(f"skipped_count = {run_payload['skipped_count']}")
        click.echo(f"error_count = {run_payload['error_count']}")


if __name__ == "__main__":
    cli()
