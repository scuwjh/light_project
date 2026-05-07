from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import click
from tqdm import tqdm

from run_memory_simulator import DEFAULT_INPUT_FILE, build_simulation_cases_from_raw_file, resolve_input_data_source
from mem0.memory.utils import render_xml_chat_messages
from src.experiment_protocol.io import write_json
from src.fact_prompt_lab.runner import (
    append_jsonl,
    build_openai_response_fn,
    extract_json_candidate,
    normalize_openai_base_url,
)
from src.shared_env import load_root_env


DEFAULT_PROMPT_FILE = Path("prompts/anchor_summary/anchor_summary_v1.md")
DEFAULT_MODEL_NAME = "gpt-oss-120b-cheap"
DEFAULT_BASE_URL = "http://192.168.12.226:7000"
DEFAULT_OUTPUT_DIR = Path("outputs/anchor_memory")
DEFAULT_TIMEOUT_SEC = 120
DEFAULT_ANCHOR_EVERY_ROUNDS = 2
DEFAULT_WINDOW_SIZE = 10
DEFAULT_MAX_ROUNDS = 5
DEFAULT_TEMPERATURE = 0.0
DEFAULT_ESTIMATED_PROMPT_PRICE_PER_MILLION_TOKENS = 0.039
DEFAULT_ESTIMATED_COMPLETION_PRICE_PER_MILLION_TOKENS = 0.19


load_root_env()


def safe_slug(value: str, fallback: str) -> str:
    normalized = "".join(ch if ch.isalnum() else "_" for ch in str(value).strip())
    collapsed = "_".join(part for part in normalized.split("_") if part)
    return (collapsed or fallback)[:80]


def build_short_hash(*parts: str) -> str:
    digest = hashlib.md5("::".join(parts).encode("utf-8")).hexdigest()
    return digest[:12]


def normalize_usage(usage: dict[str, Any] | None) -> dict[str, Any]:
    usage = usage if isinstance(usage, dict) else {}
    prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
    completion_tokens = int(usage.get("completion_tokens", 0) or 0)
    total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)
    estimated_cost = (
        prompt_tokens / 1_000_000 * DEFAULT_ESTIMATED_PROMPT_PRICE_PER_MILLION_TOKENS
        + completion_tokens / 1_000_000 * DEFAULT_ESTIMATED_COMPLETION_PRICE_PER_MILLION_TOKENS
    )
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost": estimated_cost,
    }


def extract_prompt_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8").strip()
    if not text.startswith("```") and "```" not in text:
        return text
    lines = text.splitlines()
    in_block = False
    collected: list[str] = []
    for line in lines:
        if line.strip().startswith("```"):
            if not in_block:
                in_block = True
                continue
            break
        if in_block:
            collected.append(line)
    extracted = "\n".join(collected).strip()
    return extracted or text


def build_conversation_groups(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        conversation_id = str(row.get("conversation_id", "")).strip()
        if not conversation_id:
            continue
        grouped.setdefault(conversation_id, []).append(row)
    for conversation_id, items in grouped.items():
        grouped[conversation_id] = sorted(items, key=lambda item: int(item.get("round_index", 0) or 0))
    return grouped


def extract_message_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and str(item.get("type", "")).strip() == "text":
                text = str(item.get("text", "")).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts).strip()
    return ""


def build_round_rows_from_cases(simulation_cases: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for case in simulation_cases:
        for round_item in getattr(case, "rounds", []):
            rows.append(
                {
                    "case_id": str(getattr(case, "case_id", "") or "").strip(),
                    "conversation_id": str(getattr(case, "conversation_id", "") or "").strip(),
                    "round_index": int(getattr(round_item, "round_index", 0) or 0),
                    "messages": list(getattr(round_item, "messages", []) or []),
                    "input_text": str(getattr(round_item, "input_text", "") or "").strip(),
                    "user_name": str(getattr(case, "user_name", "") or "").strip(),
                    "assistant_name": str(getattr(case, "assistant_name", "") or "").strip(),
                    "bot_prompt": getattr(case, "bot_prompt", None),
                }
            )
    return rows


def count_words(value: str) -> int:
    return len(re.findall(r"\b\w+\b", value or ""))


def render_messages(rows: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for row in rows:
        round_index = int(row.get("round_index", 0) or 0)
        lines.append(f"[Round {round_index}]")
        for message in row.get("messages", []):
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", "unknown")).strip() or "unknown"
            content = extract_message_content(message.get("content"))
            if not content:
                continue
            lines.append(f"{role}: {content}")
        lines.append("")
    return "\n".join(lines).strip()


def build_recent_messages_xml(rows: list[dict[str, Any]]) -> str:
    root = ET.Element("recent_rounds")
    for row in rows:
        round_index = int(row.get("round_index", 0) or 0)
        round_elem = ET.SubElement(root, "round", index=str(round_index))
        messages = row.get("messages", []) if isinstance(row.get("messages"), list) else []
        normalized_messages: list[dict[str, str]] = []
        for message in messages:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", "")).strip()
            content = extract_message_content(message.get("content"))
            if not role or not content:
                continue
            normalized_messages.append({"role": role, "content": content})
        user_name = str(row.get("user_name") or "User").strip() or "User"
        assistant_name = str(row.get("assistant_name") or "Assistant").strip() or "Assistant"
        conversation_xml = render_xml_chat_messages(
            normalized_messages,
            user_prefix=user_name,
            bot_prefix=assistant_name,
            add_index=False,
        )
        try:
            conversation_elem = ET.fromstring(conversation_xml)
        except ET.ParseError:
            conversation_elem = ET.Element("conversation")
            conversation_elem.text = conversation_xml
        round_elem.append(conversation_elem)
    xml_string = ET.tostring(root, encoding="unicode")
    return xml_string.replace("><", ">\n<")


def collect_persistent_facts(rows: list[dict[str, Any]], max_items: int) -> list[str]:
    if max_items <= 0:
        return []
    collected: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for fact in row.get("facts", []):
            text = str(fact).strip()
            if not text or text in seen:
                continue
            seen.add(text)
            collected.append(text)
            if len(collected) >= max_items:
                return collected
    return collected


def schedule_anchor_events(
    conversation_rows: dict[str, list[dict[str, Any]]],
    *,
    anchor_every_rounds: int,
    flush_tail: bool,
) -> list[dict[str, Any]]:
    if anchor_every_rounds <= 0:
        raise click.ClickException("--anchor-every-rounds 必须大于 0。")
    events: list[dict[str, Any]] = []
    for conversation_id in sorted(conversation_rows):
        rows = conversation_rows[conversation_id]
        pending: list[dict[str, Any]] = []
        anchor_index = 0
        case_id = str(rows[0].get("case_id", "")).strip() if rows else ""
        for row in rows:
            pending.append(row)
            if len(pending) >= anchor_every_rounds:
                anchor_index += 1
                selected_rows = list(pending)
                pending = []
                events.append(
                    {
                        "conversation_id": conversation_id,
                        "case_id": case_id,
                        "anchor_index": anchor_index,
                        "rows": selected_rows,
                        "source_round_indices": [int(item.get("round_index", 0) or 0) for item in selected_rows],
                        "is_tail_flush": False,
                    }
                )
        if flush_tail and pending:
            anchor_index += 1
            selected_rows = list(pending)
            events.append(
                {
                    "conversation_id": conversation_id,
                    "case_id": case_id,
                    "anchor_index": anchor_index,
                    "rows": selected_rows,
                    "source_round_indices": [int(item.get("round_index", 0) or 0) for item in selected_rows],
                    "is_tail_flush": True,
                }
            )
    return events


def build_user_input(*, existing_memory_anchor: str, recent_messages_xml: str, known_persistent_facts: list[str], current_anchor_word_count: int | None) -> str:
    root = ET.Element("anchor_memory_update")
    anchor_elem = ET.SubElement(root, "existing_memory_anchor")
    anchor_elem.text = existing_memory_anchor or ""

    if current_anchor_word_count is not None:
        word_count_elem = ET.SubElement(root, "current_anchor_word_count")
        word_count_elem.text = str(int(current_anchor_word_count))

    recent_elem = ET.SubElement(root, "recent_messages")
    if recent_messages_xml.strip():
        try:
            recent_elem.append(ET.fromstring(recent_messages_xml))
        except ET.ParseError:
            recent_elem.text = recent_messages_xml

    facts_elem = ET.SubElement(root, "known_persistent_facts")
    for fact in known_persistent_facts:
        fact_elem = ET.SubElement(facts_elem, "fact")
        fact_elem.text = str(fact).strip()

    xml_string = ET.tostring(root, encoding="unicode")
    return xml_string.replace("><", ">\n<")


def parse_anchor_response(content: str) -> dict[str, Any]:
    payload = json.loads(extract_json_candidate(content))
    if not isinstance(payload, dict):
        raise ValueError("anchor 响应不是 JSON object")
    return payload


def build_output_paths(
    *,
    output_dir: Path,
    source_token: str,
    model_name: str,
    anchor_every_rounds: int,
    include_facts_count: int,
    prompt_token: str,
    seed: int | None,
    temperature: float,
    inject_current_word_count: bool,
) -> tuple[str, Path, Path]:
    config_hash = build_short_hash(
        source_token,
        model_name,
        str(anchor_every_rounds),
        str(include_facts_count),
        prompt_token,
        str(seed),
        str(temperature),
        str(inject_current_word_count),
    )
    source_slug = safe_slug(source_token, "source_input")
    prompt_slug = safe_slug(prompt_token, "prompt")
    seed_slug = f"seed_{seed}" if seed is not None else "seed_none"
    temp_slug = safe_slug(str(temperature), "temp")
    inject_slug = "wc_on" if inject_current_word_count else "wc_off"
    run_token = (
        f"anchor_memory__{source_slug}__{prompt_slug}__{seed_slug}__temp_{temp_slug}__{inject_slug}__r_{anchor_every_rounds}__{config_hash}"
    )
    detail_file = output_dir / f"{run_token}__details.jsonl"
    summary_file = output_dir / f"{run_token}__summary.json"
    return run_token, detail_file, summary_file


def run_one_conversation(
    *,
    conversation_id: str,
    events: list[dict[str, Any]],
    llm_response_fn,
    prompt_text: str,
    model_name: str,
    normalized_base_url: str,
    include_facts_count: int,
    inject_current_word_count: bool,
) -> list[dict[str, Any]]:
    anchor = ""
    rows: list[dict[str, Any]] = []
    for event in events:
        source_rows = list(event["rows"])
        recent_messages = render_messages(source_rows)
        recent_messages_xml = build_recent_messages_xml(source_rows)
        known_persistent_facts = collect_persistent_facts(source_rows, include_facts_count)
        current_anchor_word_count = count_words(anchor) if inject_current_word_count else None
        messages = [
            {"role": "system", "content": prompt_text},
            {
                "role": "user",
                "content": build_user_input(
                    existing_memory_anchor=anchor,
                    recent_messages_xml=recent_messages_xml,
                    known_persistent_facts=known_persistent_facts,
                    current_anchor_word_count=current_anchor_word_count,
                ),
            },
        ]
        raw_response = ""
        usage = None
        error = ""
        parsed: dict[str, Any] = {}
        should_update = False
        updated_anchor = anchor
        try:
            response = llm_response_fn(messages)
            if isinstance(response, dict):
                raw_response = str(response.get("content", ""))
                usage_value = response.get("usage")
                if isinstance(usage_value, dict):
                    usage = usage_value
            else:
                raw_response = str(response)
            parsed = parse_anchor_response(raw_response)
            should_update = bool(parsed.get("should_update"))
            candidate_anchor = str(parsed.get("updated_memory_anchor", "")).strip()
            if should_update and candidate_anchor:
                updated_anchor = candidate_anchor
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
        usage_stats = normalize_usage(usage if isinstance(usage, dict) else None)
        row = {
            "conversation_id": conversation_id,
            "case_id": event["case_id"],
            "anchor_index": event["anchor_index"],
            "source_round_indices": event["source_round_indices"],
            "source_round_start": event["source_round_indices"][0] if event["source_round_indices"] else None,
            "source_round_end": event["source_round_indices"][-1] if event["source_round_indices"] else None,
            "is_tail_flush": bool(event["is_tail_flush"]),
            "model_name": model_name,
            "base_url": normalized_base_url,
            "anchor_before": anchor,
            "recent_messages": recent_messages,
            "recent_messages_xml": recent_messages_xml,
            "known_persistent_facts": known_persistent_facts,
            "current_anchor_word_count": current_anchor_word_count,
            "raw_response": raw_response,
            "parsed_response": parsed,
            "should_update": should_update,
            "anchor_after": updated_anchor,
            "kept_points": parsed.get("kept_points", []) if isinstance(parsed.get("kept_points", []), list) else [],
            "updated_points": parsed.get("updated_points", []) if isinstance(parsed.get("updated_points", []), list) else [],
            "removed_points": parsed.get("removed_points", []) if isinstance(parsed.get("removed_points", []), list) else [],
            "usage": usage if isinstance(usage, dict) else None,
            "usage_stats": usage_stats,
            "error": error,
        }
        rows.append(row)
        if not error:
            anchor = updated_anchor
    return rows


@click.group()
def cli() -> None:
    return None


@cli.command("run")
@click.option("--input-file", default=DEFAULT_INPUT_FILE, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="原始对话 jsonl 文件。")
@click.option("--anchor-prompt-file", default=DEFAULT_PROMPT_FILE, show_default=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--model-name", default=DEFAULT_MODEL_NAME, show_default=True)
@click.option("--base-url", default=DEFAULT_BASE_URL, show_default=True)
@click.option("--max-rounds", default=DEFAULT_MAX_ROUNDS, show_default=True, type=int, help="每个 conversation 最多切多少轮。")
@click.option("--window-size", default=DEFAULT_WINDOW_SIZE, show_default=True, type=int, help="每轮包含多少条合并后的消息。")
@click.option("--use-filp-prefix/--no-use-filp-prefix", default=True, show_default=True, help="是否使用原始数据里的 user_name / bot_name 作为消息前缀。")
@click.option("--seed", type=int, default=None, help="当传入 --max-size 时，控制抽样结果。")
@click.option("--anchor-every-rounds", default=DEFAULT_ANCHOR_EVERY_ROUNDS, show_default=True, type=int, help="每累计多少个 round 检查/更新一次 anchor。若 window_size=10，则 2 约等于 20 条消息。")
@click.option("--include-facts-count", default=0, show_default=True, type=int, help="可选辅助字段：每个 anchor step 最多附带多少条窗口内高置信 facts。默认 0 表示不附带。")
@click.option("--flush-tail/--no-flush-tail", default=True, show_default=True, help="会话尾部不足一组的 round 是否也补做一次 anchor 检查。")
@click.option("--conversation-id", "conversation_ids", multiple=True, help="只跑指定 conversation，可重复传入。")
@click.option("--max-size", type=int, default=None, help="限制本次处理的 conversation 数。")
@click.option("--max-workers", default=8, show_default=True, type=int, help="conversation 级并发数。")
@click.option("--inject-current-word-count/--no-inject-current-word-count", default=False, show_default=True, help="是否在 prompt 输入中注入当前 anchor 的单词数。")
@click.option("--temperature", default=DEFAULT_TEMPERATURE, show_default=True, type=float, help="显式传给 OpenAI-compatible 接口的 temperature。")
@click.option("--output-dir", default=DEFAULT_OUTPUT_DIR, show_default=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--timeout-sec", default=DEFAULT_TIMEOUT_SEC, show_default=True, type=int)
@click.option("--force", is_flag=True)
def run(
    input_file: Path,
    anchor_prompt_file: Path,
    model_name: str,
    base_url: str,
    max_rounds: int,
    window_size: int,
    use_filp_prefix: bool,
    seed: int | None,
    anchor_every_rounds: int,
    include_facts_count: int,
    flush_tail: bool,
    conversation_ids: tuple[str, ...],
    max_size: int | None,
    max_workers: int,
    inject_current_word_count: bool,
    temperature: float,
    output_dir: Path,
    timeout_sec: int,
    force: bool,
) -> None:
    simulation_cases = build_simulation_cases_from_raw_file(
        input_file,
        max_cases=max_size,
        max_rounds=max_rounds,
        window_size=window_size,
        use_filp_prefix=use_filp_prefix,
        seed=seed,
    )
    if not simulation_cases:
        raise click.ClickException("input_file 中没有可用的 conversation。")
    source_rows = build_round_rows_from_cases(simulation_cases)
    conversation_rows = build_conversation_groups(source_rows)
    selected_ids = {item.strip() for item in conversation_ids if item.strip()}
    if selected_ids:
        conversation_rows = {key: value for key, value in conversation_rows.items() if key in selected_ids}
    if not conversation_rows:
        raise click.ClickException("没有可用的 conversation 结果。")

    source_context = {
        "input_file": input_file.as_posix(),
        "data_source": resolve_input_data_source(input_file),
        "window_size": window_size,
        "max_rounds": max_rounds,
        "use_filp_prefix": use_filp_prefix,
        "inject_current_word_count": inject_current_word_count,
        "seed": seed,
        "temperature": temperature,
    }

    run_token, detail_file, output_summary_file = build_output_paths(
        output_dir=output_dir,
        source_token=f"{input_file.stem}__w_{window_size}__mr_{max_rounds}",
        model_name=model_name,
        anchor_every_rounds=anchor_every_rounds,
        include_facts_count=include_facts_count,
        prompt_token=anchor_prompt_file.stem,
        seed=seed,
        temperature=temperature,
        inject_current_word_count=inject_current_word_count,
    )
    if not force and detail_file.exists() and output_summary_file.exists():
        click.echo("skip_existing = true")
        click.echo(f"summary_file = {output_summary_file.as_posix()}")
        click.echo(f"detail_file = {detail_file.as_posix()}")
        click.echo("如果要覆盖重跑，请显式传 --force")
        return
    if detail_file.exists():
        detail_file.unlink()

    prompt_text = extract_prompt_text(anchor_prompt_file)
    normalized_base_url = normalize_openai_base_url(base_url)
    llm_response_fn = build_openai_response_fn(
        model_name=model_name,
        timeout_sec=timeout_sec,
        base_url_override=normalized_base_url,
        extra_request_params={"temperature": float(temperature)},
    )

    scheduled = schedule_anchor_events(
        conversation_rows,
        anchor_every_rounds=anchor_every_rounds,
        flush_tail=flush_tail,
    )
    conversation_event_map: dict[str, list[dict[str, Any]]] = {}
    for event in scheduled:
        conversation_event_map.setdefault(str(event["conversation_id"]), []).append(event)

    detail_rows: list[dict[str, Any]] = []
    progress = tqdm(total=len(scheduled), desc=f"anchor | {model_name}", unit="step", leave=True)
    try:
        worker_count = max(1, min(max_workers, len(conversation_event_map) or 1))
        if worker_count == 1:
            for conversation_id in sorted(conversation_event_map):
                rows = run_one_conversation(
                    conversation_id=conversation_id,
                    events=conversation_event_map[conversation_id],
                    llm_response_fn=llm_response_fn,
                    prompt_text=prompt_text,
                    model_name=model_name,
                    normalized_base_url=normalized_base_url,
                    include_facts_count=include_facts_count,
                    inject_current_word_count=inject_current_word_count,
                )
                for row in rows:
                    append_jsonl(detail_file, row)
                    detail_rows.append(row)
                progress.update(len(rows))
        else:
            ordered_results: dict[str, list[dict[str, Any]]] = {}
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                future_map = {
                    executor.submit(
                        run_one_conversation,
                        conversation_id=conversation_id,
                        events=conversation_event_map[conversation_id],
                        llm_response_fn=llm_response_fn,
                        prompt_text=prompt_text,
                        model_name=model_name,
                        normalized_base_url=normalized_base_url,
                        include_facts_count=include_facts_count,
                        inject_current_word_count=inject_current_word_count,
                    ): conversation_id
                    for conversation_id in sorted(conversation_event_map)
                }
                for future in as_completed(future_map):
                    result_rows = future.result()
                    ordered_results[future_map[future]] = result_rows
                    progress.update(len(result_rows))
            for conversation_id in sorted(ordered_results):
                for row in ordered_results[conversation_id]:
                    append_jsonl(detail_file, row)
                    detail_rows.append(row)
    finally:
        progress.close()

    detail_rows.sort(key=lambda item: (str(item.get("conversation_id", "")), int(item.get("anchor_index", 0) or 0)))
    conversation_stats: list[dict[str, Any]] = []
    total_updates = 0
    total_errors = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_total_tokens = 0
    total_estimated_cost = 0.0
    for conversation_id in sorted(conversation_event_map):
        rows = [row for row in detail_rows if str(row.get("conversation_id", "")).strip() == conversation_id]
        update_count = sum(1 for row in rows if bool(row.get("should_update")))
        error_count = sum(1 for row in rows if str(row.get("error", "")).strip())
        prompt_tokens = sum(int((row.get("usage_stats") or {}).get("prompt_tokens", 0) or 0) for row in rows)
        completion_tokens = sum(int((row.get("usage_stats") or {}).get("completion_tokens", 0) or 0) for row in rows)
        total_tokens = sum(int((row.get("usage_stats") or {}).get("total_tokens", 0) or 0) for row in rows)
        estimated_cost = sum(float((row.get("usage_stats") or {}).get("estimated_cost", 0.0) or 0.0) for row in rows)
        final_anchor = str(rows[-1].get("anchor_after", "")).strip() if rows else ""
        conversation_stats.append(
            {
                "conversation_id": conversation_id,
                "anchor_step_count": len(rows),
                "update_count": update_count,
                "error_count": error_count,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "estimated_cost": estimated_cost,
                "final_anchor": final_anchor,
            }
        )
        total_updates += update_count
        total_errors += error_count
        total_prompt_tokens += prompt_tokens
        total_completion_tokens += completion_tokens
        total_total_tokens += total_tokens
        total_estimated_cost += estimated_cost

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_token": run_token,
        "source_input_file": source_context["input_file"],
        "source_data_source": source_context["data_source"],
        "anchor_prompt_file": anchor_prompt_file.as_posix(),
        "model_name": model_name,
        "base_url": normalized_base_url,
        "window_size": window_size,
        "max_rounds": max_rounds,
        "use_filp_prefix": use_filp_prefix,
        "inject_current_word_count": inject_current_word_count,
        "seed": seed,
        "temperature": temperature,
        "anchor_every_rounds": anchor_every_rounds,
        "include_facts_count": include_facts_count,
        "flush_tail": flush_tail,
        "conversation_count": len(conversation_event_map),
        "scheduled_anchor_call_count": len(scheduled),
        "successful_update_count": total_updates,
        "error_count": total_errors,
        "prompt_tokens": total_prompt_tokens,
        "completion_tokens": total_completion_tokens,
        "total_tokens": total_total_tokens,
        "estimated_cost": total_estimated_cost,
        "detail_file": detail_file.as_posix(),
        "conversation_stats": conversation_stats,
    }
    write_json(output_summary_file, summary)

    click.echo(f"summary_file = {output_summary_file.as_posix()}")
    click.echo(f"detail_file = {detail_file.as_posix()}")
    click.echo(f"conversation_count = {len(conversation_event_map)}")
    click.echo(f"scheduled_anchor_call_count = {len(scheduled)}")
    click.echo(f"successful_update_count = {total_updates}")
    click.echo(f"error_count = {total_errors}")
    click.echo(f"estimated_cost = {total_estimated_cost:.6f}")


if __name__ == "__main__":
    cli()
