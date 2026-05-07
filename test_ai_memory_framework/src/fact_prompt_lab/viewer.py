from __future__ import annotations

import json
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any


@dataclass(frozen=True)
class FactRunSummary:
    file_key: str
    file_name: str
    path: Path
    prompt_name: str
    model_name: str
    ingest_mode: str
    result_count: int
    results_file: str


def build_directory_snapshot(summary_dir: Path, pattern: str = "*.json") -> str:
    if not summary_dir.exists():
        return "missing"
    parts: list[str] = []
    for path in sorted(summary_dir.glob(pattern)):
        stat = path.stat()
        parts.append(f"{path.name}:{stat.st_mtime_ns}:{stat.st_size}")
    return "|".join(parts)


def build_file_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    stat = path.stat()
    return f"{path.name}:{stat.st_mtime_ns}:{stat.st_size}"


def discover_fact_run_summaries(summary_dir: Path) -> list[FactRunSummary]:
    results: list[FactRunSummary] = []
    for path in sorted(summary_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        results.append(
            FactRunSummary(
                file_key=path.as_posix(),
                file_name=path.name,
                path=path,
                prompt_name=str(payload.get("prompt_name", "")),
                model_name=str(payload.get("model_name", "")),
                ingest_mode=str(payload.get("ingest_mode", "")),
                result_count=int(payload.get("result_count", 0)),
                results_file=str(payload.get("results_file", "")),
            )
        )
    return results


def load_fact_run_results(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def filter_summaries(
    summaries: list[FactRunSummary],
    *,
    selected_prompt_names: set[str] | None = None,
    selected_model_names: set[str] | None = None,
) -> list[FactRunSummary]:
    filtered = summaries
    if selected_prompt_names:
        filtered = [summary for summary in filtered if summary.prompt_name in selected_prompt_names]
    if selected_model_names:
        filtered = [summary for summary in filtered if summary.model_name in selected_model_names]
    return filtered


def collect_case_ids(rows_by_file: dict[str, list[dict[str, Any]]]) -> list[str]:
    case_ids: set[str] = set()
    for rows in rows_by_file.values():
        for row in rows:
            case_id = str(row.get("case_id", "")).strip()
            if case_id:
                case_ids.add(case_id)
    return sorted(case_ids)


def build_fact_run_stats(rows: list[dict[str, Any]], allowed_case_ids: set[str] | None = None) -> dict[str, Any]:
    filtered_rows = [row for row in rows if row.get("case_id") and (allowed_case_ids is None or row["case_id"] in allowed_case_ids)]
    fact_count_distribution: Counter[int] = Counter()
    fact_lengths: list[int] = []
    non_empty_case_count = 0
    for row in filtered_rows:
        facts = [str(item).strip() for item in row.get("facts", []) if str(item).strip()]
        fact_count_distribution[len(facts)] += 1
        if facts:
            non_empty_case_count += 1
        for fact in facts:
            fact_lengths.append(len(fact))
    return {
        "case_count": len(filtered_rows),
        "total_fact_count": len(fact_lengths),
        "non_empty_case_count": non_empty_case_count,
        "avg_facts_per_case": round(len(fact_lengths) / len(filtered_rows), 2) if filtered_rows else 0.0,
        "avg_fact_length": round(sum(fact_lengths) / len(fact_lengths), 2) if fact_lengths else 0.0,
        "median_fact_length": float(median(fact_lengths)) if fact_lengths else 0.0,
        "min_fact_length": min(fact_lengths) if fact_lengths else 0,
        "max_fact_length": max(fact_lengths) if fact_lengths else 0,
        "fact_count_distribution": dict(fact_count_distribution),
        "fact_lengths": fact_lengths,
        "fact_length_bucket_distribution": _build_length_buckets(fact_lengths),
    }


def build_case_comparison_text(
    context_text: str,
    case_rows: list[tuple[FactRunSummary, dict[str, Any]]],
) -> str:
    lines = ["上下文:", context_text.strip()]
    for summary, row in case_rows:
        lines.append(f"{summary.model_name}提取结果:")
        facts = [str(item).strip() for item in row.get("facts", []) if str(item).strip()]
        if facts:
            lines.extend([f"- {fact}" for fact in facts])
        else:
            lines.append("无提取结果")
    return "\n".join(lines).strip()


def sample_case_ids(case_ids: list[str], *, sample_size: int, shuffle_seed: int) -> list[str]:
    if sample_size <= 0 or not case_ids:
        return []
    target_size = min(sample_size, len(case_ids))
    return random.Random(shuffle_seed).sample(case_ids, k=target_size)


def build_export_text_for_case_ids(
    case_ids: list[str],
    selected_summaries: list[FactRunSummary],
    rows_by_file: dict[str, list[dict[str, Any]]],
) -> str:
    sections: list[str] = []
    for case_id in case_ids:
        case_rows: list[tuple[FactRunSummary, dict[str, Any]]] = []
        for summary in selected_summaries:
            matched_row = _find_case_row(rows_by_file.get(summary.file_name, []), case_id)
            if matched_row is not None:
                case_rows.append((summary, matched_row))
        if not case_rows:
            continue
        context_text = str(case_rows[0][1].get("input_text", "")).strip()
        sections.append(f"===== CASE: {case_id} =====")
        sections.append(build_case_comparison_text(context_text, case_rows))
    return "\n\n".join(sections).strip()


def _find_case_row(rows: list[dict[str, Any]], case_id: str) -> dict[str, Any] | None:
    for row in rows:
        if row.get("case_id") == case_id:
            return row
    return None


def _build_length_buckets(lengths: list[int]) -> dict[str, int]:
    buckets = {
        "1-20": 0,
        "21-40": 0,
        "41-80": 0,
        "81-160": 0,
        "161+": 0,
    }
    for length in lengths:
        if 1 <= length <= 20:
            buckets["1-20"] += 1
        elif length <= 40:
            buckets["21-40"] += 1
        elif length <= 80:
            buckets["41-80"] += 1
        elif length <= 160:
            buckets["81-160"] += 1
        else:
            buckets["161+"] += 1
    return {key: value for key, value in buckets.items() if value > 0}
