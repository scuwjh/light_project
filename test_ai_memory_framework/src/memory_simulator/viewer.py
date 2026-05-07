from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.fact_prompt_lab.viewer import build_directory_snapshot, build_file_snapshot


@dataclass(frozen=True)
class SimulationRunSummary:
    file_key: str
    file_name: str
    path: Path
    input_file: str
    data_source: str
    fact_prompt_name: str
    update_prompt_name: str
    model_name: str
    ingest_mode: str
    window_size: int
    result_count: int
    results_file: str


def _infer_window_size(payload: dict[str, Any]) -> int:
    raw_window_size = payload.get("window_size")
    if isinstance(raw_window_size, int) and raw_window_size > 0:
        return raw_window_size
    ingest_mode = str(payload.get("ingest_mode", "")).strip().lower()
    if ingest_mode.startswith("window_"):
        suffix = ingest_mode.removeprefix("window_")
        if suffix.isdigit():
            return int(suffix)
    return 10


def discover_simulation_run_summaries(summary_dir: Path) -> list[SimulationRunSummary]:
    summaries: list[SimulationRunSummary] = []
    for path in sorted(summary_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        summaries.append(
            SimulationRunSummary(
                file_key=path.as_posix(),
                file_name=path.name,
                path=path,
                input_file=str(payload.get("input_file", "")),
                data_source=_normalize_data_source(str(payload.get("data_source", "")), str(payload.get("input_file", ""))),
                fact_prompt_name=str(payload.get("fact_prompt_name", "")),
                update_prompt_name=str(payload.get("update_prompt_name", "")),
                model_name=str(payload.get("model_name", "")),
                ingest_mode=str(payload.get("ingest_mode", "")),
                window_size=_infer_window_size(payload),
                result_count=int(payload.get("result_count", 0)),
                results_file=str(payload.get("results_file", "")),
            )
        )
    return summaries


def load_simulation_results(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def collect_case_ids(rows_by_file: dict[str, list[dict[str, Any]]]) -> list[str]:
    case_ids: set[str] = set()
    for rows in rows_by_file.values():
        for row in rows:
            case_id = str(row.get("case_id", "")).strip()
            if case_id:
                case_ids.add(case_id)
    return sorted(case_ids)


def collect_round_ids(rows: list[dict[str, Any]], *, case_id: str) -> list[int]:
    round_ids = {
        int(row.get("round_index", 0))
        for row in rows
        if str(row.get("case_id", "")).strip() == case_id and int(row.get("round_index", 0)) > 0
    }
    return sorted(round_ids)


def filter_summaries(
    summaries: list[SimulationRunSummary],
    *,
    selected_data_sources: set[str] | None = None,
    selected_fact_prompt_names: set[str] | None = None,
    selected_update_prompt_names: set[str] | None = None,
    selected_model_names: set[str] | None = None,
    selected_window_sizes: set[int] | None = None,
) -> list[SimulationRunSummary]:
    filtered = summaries
    if selected_data_sources:
        filtered = [summary for summary in filtered if summary.data_source in selected_data_sources]
    if selected_fact_prompt_names:
        filtered = [summary for summary in filtered if summary.fact_prompt_name in selected_fact_prompt_names]
    if selected_update_prompt_names:
        filtered = [summary for summary in filtered if summary.update_prompt_name in selected_update_prompt_names]
    if selected_model_names:
        filtered = [summary for summary in filtered if summary.model_name in selected_model_names]
    if selected_window_sizes:
        filtered = [summary for summary in filtered if summary.window_size in selected_window_sizes]
    return filtered


def build_round_stats(rows: list[dict[str, Any]], *, case_id: str | None = None) -> dict[str, Any]:
    filtered_rows = [row for row in rows if case_id is None or row.get("case_id") == case_id]
    total_rounds = len(filtered_rows)
    total_facts = sum(len([fact for fact in row.get("facts", []) if str(fact).strip()]) for row in filtered_rows)
    total_actions = sum(len([action for action in row.get("actions", []) if isinstance(action, dict)]) for row in filtered_rows)
    error_count = sum(1 for row in filtered_rows if _has_error(row.get("error")))
    usage_stats = build_usage_stats(filtered_rows)
    return {
        "round_count": total_rounds,
        "total_fact_count": total_facts,
        "total_action_count": total_actions,
        "error_count": error_count,
        "prompt_tokens": usage_stats["prompt_tokens"],
        "completion_tokens": usage_stats["completion_tokens"],
        "total_tokens": usage_stats["total_tokens"],
        "usage_row_count": usage_stats["usage_row_count"],
    }


def build_round_timeline(rows: list[dict[str, Any]], *, case_id: str) -> list[dict[str, Any]]:
    filtered_rows = [
        row
        for row in rows
        if str(row.get("case_id", "")).strip() == case_id and int(row.get("round_index", 0)) > 0
    ]
    return [
        {"round_index": int(row.get("round_index", 0)), "row": row}
        for row in sorted(filtered_rows, key=lambda item: int(item.get("round_index", 0)))
    ]


def build_memory_diff(memory_before: list[dict[str, Any]], memory_after: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    before_by_id = {str(item.get("id", "")).strip(): item for item in memory_before if str(item.get("id", "")).strip()}
    after_by_id = {str(item.get("id", "")).strip(): item for item in memory_after if str(item.get("id", "")).strip()}

    added: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    deleted: list[dict[str, Any]] = []

    for memory_id in sorted(after_by_id):
        if memory_id not in before_by_id:
            added.append({"id": memory_id, "after": after_by_id[memory_id]})
            continue
        before_item = before_by_id[memory_id]
        after_item = after_by_id[memory_id]
        before_text = str(before_item.get("text", ""))
        after_text = str(after_item.get("text", ""))
        if before_text != after_text:
            updated.append({"id": memory_id, "before": before_item, "after": after_item})

    for memory_id in sorted(before_by_id):
        if memory_id not in after_by_id:
            deleted.append({"id": memory_id, "before": before_by_id[memory_id]})

    return {
        "added": added,
        "updated": updated,
        "deleted": deleted,
    }


def build_usage_stats(rows: list[dict[str, Any]]) -> dict[str, int]:
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0
    usage_row_count = 0
    for row in rows:
        usage = row.get("usage")
        if not isinstance(usage, dict):
            continue
        usage_row_count += 1
        prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
        completion_tokens += int(usage.get("completion_tokens", 0) or 0)
        total_tokens += int(usage.get("total_tokens", 0) or 0)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "usage_row_count": usage_row_count,
    }


def build_token_usage_table(
    summaries: list[SimulationRunSummary],
    rows_by_file: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    table: list[dict[str, Any]] = []
    for summary in summaries:
        rows = rows_by_file.get(summary.file_name, [])
        usage_stats = build_usage_stats(rows)
        role_stats = _build_role_stats(rows)
        round_count = len(rows)
        case_count = len({str(row.get("case_id", "")).strip() for row in rows if str(row.get("case_id", "")).strip()})
        error_count = sum(1 for row in rows if _has_error(row.get("error")))
        avg_prompt_tokens_per_round = usage_stats["prompt_tokens"] / round_count if round_count else 0.0
        avg_completion_tokens_per_round = usage_stats["completion_tokens"] / round_count if round_count else 0.0
        avg_total_tokens_per_round = usage_stats["total_tokens"] / round_count if round_count else 0.0
        avg_total_tokens_per_case = usage_stats["total_tokens"] / case_count if case_count else 0.0
        table.append(
            {
                "file_name": summary.file_name,
                "file_key": summary.file_key,
                "results_file": summary.results_file,
                "fact_prompt_name": summary.fact_prompt_name,
                "update_prompt_name": summary.update_prompt_name,
                "model_name": summary.model_name,
                "window_size": summary.window_size,
                "round_count": round_count,
                "case_count": case_count,
                "error_count": error_count,
                "usage_row_count": usage_stats["usage_row_count"],
                "prompt_tokens": usage_stats["prompt_tokens"],
                "completion_tokens": usage_stats["completion_tokens"],
                "total_tokens": usage_stats["total_tokens"],
                "avg_prompt_tokens_per_round": avg_prompt_tokens_per_round,
                "avg_completion_tokens_per_round": avg_completion_tokens_per_round,
                "avg_total_tokens_per_round": avg_total_tokens_per_round,
                "avg_total_tokens_per_case": avg_total_tokens_per_case,
                **role_stats,
            }
        )
    return table


def build_default_ai_user_text_ratio(rows_by_file: dict[str, list[dict[str, Any]]]) -> float:
    total_user_chars = 0
    total_ai_chars = 0
    for rows in rows_by_file.values():
        role_stats = _build_role_stats(rows)
        total_user_chars += int(role_stats["user_char_count"])
        total_ai_chars += int(role_stats["ai_char_count"])
    if total_user_chars <= 0:
        return 1.0
    return total_ai_chars / total_user_chars


def build_prompt_library(
    summaries: list[SimulationRunSummary],
    rows_by_file: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    library: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str, str]] = set()
    for summary in summaries:
        rows = rows_by_file.get(summary.file_name, [])
        prompt_row = next((row for row in rows if isinstance(row, dict)), None)
        if prompt_row is None:
            continue
        fact_prompt_file = str(prompt_row.get("fact_prompt_file", "")).strip()
        update_prompt_file = str(prompt_row.get("update_prompt_file", "")).strip()
        update_prompt_full_text = str(prompt_row.get("update_prompt_text", "")).strip()
        key = (
            summary.fact_prompt_name,
            fact_prompt_file,
            summary.update_prompt_name,
            update_prompt_file,
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        library.append(
            {
                "fact_prompt_name": summary.fact_prompt_name,
                "fact_prompt_file": fact_prompt_file,
                "fact_prompt_text": _read_prompt_file(fact_prompt_file),
                "update_prompt_name": summary.update_prompt_name,
                "update_prompt_file": update_prompt_file,
                "update_prompt_core_text": extract_update_prompt_core(update_prompt_full_text),
                "update_prompt_full_text": update_prompt_full_text,
                "source_run_file": summary.file_name,
            }
        )
    return library


def extract_update_prompt_core(update_prompt_text: str) -> str:
    full_text = update_prompt_text.strip()
    if not full_text:
        return ""
    anchors = [
        "Below is the current content of my memory",
        "Current memory is empty.",
    ]
    cut_positions = [full_text.find(anchor) for anchor in anchors if full_text.find(anchor) >= 0]
    if not cut_positions:
        return full_text
    return full_text[: min(cut_positions)].strip()


def estimate_total_token_usage(
    token_row: dict[str, Any],
    *,
    ai_user_text_ratio: float,
    total_message_count: int,
    conversation_count: int,
) -> dict[str, float]:
    safe_total_messages = max(float(total_message_count), 0.0)
    safe_conversations = max(float(conversation_count), 1.0)
    safe_ratio = max(float(ai_user_text_ratio), 0.0)
    avg_messages_per_round = max(float(token_row.get("avg_messages_per_round", 0.0) or 0.0), 1.0)
    avg_prompt_tokens_per_round = max(float(token_row.get("avg_prompt_tokens_per_round", 0.0) or 0.0), 0.0)
    avg_completion_tokens_per_round = max(float(token_row.get("avg_completion_tokens_per_round", 0.0) or 0.0), 0.0)
    avg_user_chars_per_message = max(float(token_row.get("avg_user_chars_per_message", 0.0) or 0.0), 1.0)
    avg_ai_chars_per_message = max(float(token_row.get("avg_ai_chars_per_message", 0.0) or 0.0), 1.0)
    observed_ratio = max(float(token_row.get("avg_ai_user_text_ratio", 0.0) or 0.0), 0.0)

    estimated_user_messages = safe_total_messages / (1.0 + safe_ratio)
    estimated_ai_messages = safe_total_messages - estimated_user_messages
    estimated_round_count = safe_total_messages / avg_messages_per_round
    estimated_messages_per_conversation = safe_total_messages / safe_conversations
    estimated_rounds_per_conversation = estimated_round_count / safe_conversations

    observed_avg_chars_per_message = (
        avg_user_chars_per_message + observed_ratio * avg_ai_chars_per_message
    ) / (1.0 + observed_ratio)
    estimated_avg_chars_per_message = (
        avg_user_chars_per_message + safe_ratio * avg_ai_chars_per_message
    ) / (1.0 + safe_ratio)
    ratio_scale = estimated_avg_chars_per_message / max(observed_avg_chars_per_message, 1.0)

    estimated_prompt_tokens = estimated_round_count * avg_prompt_tokens_per_round * ratio_scale
    estimated_completion_tokens = estimated_round_count * avg_completion_tokens_per_round
    estimated_total_tokens = estimated_prompt_tokens + estimated_completion_tokens

    return {
        "estimated_user_messages": estimated_user_messages,
        "estimated_ai_messages": estimated_ai_messages,
        "estimated_round_count": estimated_round_count,
        "estimated_messages_per_conversation": estimated_messages_per_conversation,
        "estimated_rounds_per_conversation": estimated_rounds_per_conversation,
        "ratio_scale": ratio_scale,
        "estimated_prompt_tokens": estimated_prompt_tokens,
        "estimated_completion_tokens": estimated_completion_tokens,
        "estimated_total_tokens": estimated_total_tokens,
    }


def sample_case_ids(case_ids: list[str], *, sample_size: int, shuffle_seed: int) -> list[str]:
    if sample_size <= 0 or not case_ids:
        return []
    target_size = min(sample_size, len(case_ids))
    return random.Random(shuffle_seed).sample(case_ids, k=target_size)


def build_round_comparison_text(
    round_input_text: str,
    case_rows: list[tuple[SimulationRunSummary, dict[str, Any]]],
) -> str:
    lines = ["上下文:", round_input_text.strip()]
    for summary, row in case_rows:
        lines.append("--------------------")
        lines.append(f"{summary.model_name} | {summary.fact_prompt_name} | {summary.update_prompt_name}")
        facts = [str(item).strip() for item in row.get("facts", []) if str(item).strip()]
        retrieved_old_memories = [item for item in row.get("retrieved_old_memories", []) if isinstance(item, dict)]
        actions = [item for item in row.get("actions", []) if isinstance(item, dict)]
        is_noop = not facts and not row.get("error")
        lines.append("Facts:")
        if is_noop:
            lines.append("- (fact 为空，server 跳过 update 阶段，no-op)")
            continue
        lines.extend([f"- {fact}" for fact in facts] or ["- 无"])
        lines.append("Retrieved Memories:")
        if retrieved_old_memories:
            for memory in retrieved_old_memories:
                memory_id = str(memory.get("id", "")).strip()
                memory_text = str(memory.get("text", "")).strip()
                lines.append(f"- {memory_id}: {memory_text}")
        else:
            lines.append("- 无")
        lines.append("Actions:")
        if actions:
            for action in actions:
                event = str(action.get("event", "")).strip() or "UNKNOWN"
                text = str(action.get("text", "")).strip()
                lines.append(f"- {event}: {text}")
        else:
            lines.append("- 无")
    return "\n".join(lines).strip()


def build_export_text_for_case_ids(
    case_ids: list[str],
    selected_summaries: list[SimulationRunSummary],
    rows_by_file: dict[str, list[dict[str, Any]]],
) -> str:
    sections: list[str] = []
    for case_id in case_ids:
        case_round_ids = sorted(
            {
                int(row.get("round_index", 0))
                for rows in rows_by_file.values()
                for row in rows
                if str(row.get("case_id", "")).strip() == case_id and int(row.get("round_index", 0)) > 0
            }
        )
        if not case_round_ids:
            continue
        sections.append(f"===== CASE: {case_id} =====")
        bot_prompt = ""
        for rows in rows_by_file.values():
            for row in rows:
                if str(row.get("case_id", "")).strip() != case_id:
                    continue
                raw_bot_prompt = row.get("bot_prompt")
                bot_prompt = "" if raw_bot_prompt is None else str(raw_bot_prompt).strip()
                if bot_prompt:
                    break
            if bot_prompt:
                break
        sections.append("===== BOT PROMPT =====")
        sections.append(bot_prompt or "无")
        for round_index in case_round_ids:
            case_rows: list[tuple[SimulationRunSummary, dict[str, Any]]] = []
            for summary in selected_summaries:
                matched_row = _find_case_round_row(rows_by_file.get(summary.file_name, []), case_id, round_index)
                if matched_row is not None:
                    case_rows.append((summary, matched_row))
            if not case_rows:
                continue
            sections.append(f"===== ROUND: {round_index} =====")
            round_input_text = str(case_rows[0][1].get("input_text", "")).strip()
            sections.append(build_round_comparison_text(round_input_text, case_rows))
        final_memory_lines: list[str] = []
        for summary in selected_summaries:
            snapshot = build_final_memory_snapshot(rows_by_file.get(summary.file_name, []), case_id=case_id)
            if snapshot is None:
                continue
            final_memory_lines.append("--------------------")
            final_memory_lines.append(f"{summary.model_name} | {summary.fact_prompt_name} | {summary.update_prompt_name}")
            memories = snapshot["memories"]
            if memories:
                for memory in memories:
                    memory_id = str(memory.get("id", "")).strip()
                    memory_text = str(memory.get("text", "")).strip()
                    final_memory_lines.append(f"- {memory_id}: {memory_text}")
            else:
                final_memory_lines.append("- 无")
        if final_memory_lines:
            sections.append("===== FINAL MEMORY =====")
            sections.extend(final_memory_lines)
    return "\n\n".join(sections).strip()


def build_final_memory_snapshot(rows: list[dict[str, Any]], *, case_id: str) -> dict[str, Any] | None:
    timeline = build_round_timeline(rows, case_id=case_id)
    if not timeline:
        return None
    last_item = timeline[-1]
    row = last_item["row"]
    return {
        "round_index": last_item["round_index"],
        "memories": list(row.get("memory_after", [])),
        "row": row,
    }


def _find_case_round_row(rows: list[dict[str, Any]], case_id: str, round_index: int) -> dict[str, Any] | None:
    for row in rows:
        if row.get("case_id") == case_id and int(row.get("round_index", 0)) == round_index:
            return row
    return None


def _build_role_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    round_count = len(rows)
    total_message_count = 0
    total_user_messages = 0
    total_ai_messages = 0
    total_user_chars = 0
    total_ai_chars = 0
    for row in rows:
        for message in row.get("messages", []):
            role = str(message.get("role", "")).strip().lower()
            text = _extract_message_text(message)
            total_message_count += 1
            if role == "user":
                total_user_messages += 1
                total_user_chars += len(text)
            elif role == "assistant":
                total_ai_messages += 1
                total_ai_chars += len(text)
    avg_messages_per_round = total_message_count / round_count if round_count else 0.0
    avg_user_messages_per_round = total_user_messages / round_count if round_count else 0.0
    avg_ai_messages_per_round = total_ai_messages / round_count if round_count else 0.0
    avg_ai_user_ratio = total_ai_messages / total_user_messages if total_user_messages else 1.0
    avg_ai_user_text_ratio = total_ai_chars / total_user_chars if total_user_chars else 1.0
    avg_user_chars_per_message = total_user_chars / total_user_messages if total_user_messages else 0.0
    avg_ai_chars_per_message = total_ai_chars / total_ai_messages if total_ai_messages else 0.0
    return {
        "message_count": total_message_count,
        "user_message_count": total_user_messages,
        "ai_message_count": total_ai_messages,
        "user_char_count": total_user_chars,
        "ai_char_count": total_ai_chars,
        "avg_messages_per_round": avg_messages_per_round,
        "avg_user_messages_per_round": avg_user_messages_per_round,
        "avg_ai_messages_per_round": avg_ai_messages_per_round,
        "avg_ai_user_ratio": avg_ai_user_ratio,
        "avg_ai_user_text_ratio": avg_ai_user_text_ratio,
        "avg_user_chars_per_message": avg_user_chars_per_message,
        "avg_ai_chars_per_message": avg_ai_chars_per_message,
    }


def _extract_message_text(message: dict[str, Any]) -> str:
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
                if text:
                    chunks.append(text)
            else:
                text = str(item).strip()
                if text:
                    chunks.append(text)
        return "\n".join(chunks)
    return str(content)


def _has_error(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def _read_prompt_file(path_str: str) -> str:
    normalized_path = path_str.strip()
    if not normalized_path:
        return ""
    path = Path(normalized_path)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def _normalize_data_source(data_source: str, input_file: str) -> str:
    normalized = data_source.strip().lower()
    if normalized:
        return normalized
    normalized_input_file = input_file.strip().lower()
    if "accursh" in normalized_input_file:
        return "accursh"
    if "chaiting" in normalized_input_file:
        return "chaiting"
    return "unknown"


__all__ = [
    "SimulationRunSummary",
    "build_directory_snapshot",
    "build_default_ai_user_text_ratio",
    "build_export_text_for_case_ids",
    "build_final_memory_snapshot",
    "build_memory_diff",
    "build_prompt_library",
    "build_file_snapshot",
    "build_token_usage_table",
    "build_round_comparison_text",
    "build_round_timeline",
    "build_round_stats",
    "build_usage_stats",
    "collect_case_ids",
    "collect_round_ids",
    "discover_simulation_run_summaries",
    "estimate_total_token_usage",
    "extract_update_prompt_core",
    "filter_summaries",
    "load_simulation_results",
    "sample_case_ids",
]
