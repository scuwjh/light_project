from __future__ import annotations

import json
import random
from pathlib import Path

from src.fact_prompt_lab.viewer import (
    FactRunSummary,
    build_directory_snapshot,
    build_case_comparison_text,
    build_export_text_for_case_ids,
    build_file_snapshot,
    build_fact_run_stats,
    collect_case_ids,
    discover_fact_run_summaries,
    filter_summaries,
    load_fact_run_results,
    sample_case_ids,
)


def test_discover_fact_run_summaries_returns_sorted_metadata(tmp_path: Path) -> None:
    (tmp_path / "b.json").write_text(
        json.dumps({"prompt_name": "b", "model_name": "gpt-4o-mini", "results_file": "b.jsonl"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (tmp_path / "a.json").write_text(
        json.dumps({"prompt_name": "a", "model_name": "gpt-5-mini", "results_file": "a.jsonl"}, ensure_ascii=False),
        encoding="utf-8",
    )

    summaries = discover_fact_run_summaries(tmp_path)

    assert [item.file_name for item in summaries] == ["a.json", "b.json"]
    assert summaries[0].prompt_name == "a"
    assert summaries[0].model_name == "gpt-5-mini"


def test_load_fact_run_results_reads_jsonl_records(tmp_path: Path) -> None:
    result_file = tmp_path / "run.jsonl"
    result_file.write_text(
        "\n".join(
            [
                json.dumps({"case_id": "c1", "facts": ["Name is John"]}, ensure_ascii=False),
                json.dumps({"case_id": "c2", "facts": ["Likes jazz"]}, ensure_ascii=False),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    rows = load_fact_run_results(result_file)

    assert [row["case_id"] for row in rows] == ["c1", "c2"]


def test_build_fact_run_stats_aggregates_count_and_length_distribution() -> None:
    rows = [
        {"case_id": "c1", "facts": ["short", "a bit longer"]},
        {"case_id": "c2", "facts": []},
        {"case_id": "c3", "facts": ["this is definitely longer than twenty chars"]},
    ]

    stats = build_fact_run_stats(rows, allowed_case_ids={"c1", "c2", "c3"})

    assert stats["case_count"] == 3
    assert stats["total_fact_count"] == 3
    assert stats["non_empty_case_count"] == 2
    assert stats["fact_count_distribution"] == {0: 1, 2: 1, 1: 1}
    assert stats["fact_lengths"] == [5, 12, 43]
    assert stats["fact_length_bucket_distribution"]["1-20"] == 2
    assert stats["fact_length_bucket_distribution"]["41-80"] == 1


def test_filter_summaries_filters_by_prompt_and_model() -> None:
    summaries = [
        FactRunSummary("a", "a.json", Path("a.json"), "fact_v1", "gpt-4o-mini", "pair_slice", 10, "a.jsonl"),
        FactRunSummary("b", "b.json", Path("b.json"), "fact_v1", "gpt-5-mini", "pair_slice", 10, "b.jsonl"),
        FactRunSummary("c", "c.json", Path("c.json"), "fact_v2", "gpt-4o-mini", "pair_slice", 10, "c.jsonl"),
    ]

    filtered = filter_summaries(summaries, selected_prompt_names={"fact_v1"}, selected_model_names={"gpt-5-mini"})

    assert [item.file_name for item in filtered] == ["b.json"]


def test_collect_case_ids_uses_union_not_intersection() -> None:
    rows_by_file = {
        "a.json": [{"case_id": "c1"}, {"case_id": "c2"}],
        "b.json": [{"case_id": "c2"}, {"case_id": "c3"}],
    }

    assert collect_case_ids(rows_by_file) == ["c1", "c2", "c3"]


def test_build_directory_snapshot_changes_when_summary_files_change(tmp_path: Path) -> None:
    first = tmp_path / "a.json"
    first.write_text(json.dumps({"prompt_name": "a"}, ensure_ascii=False), encoding="utf-8")

    snapshot_before = build_directory_snapshot(tmp_path, "*.json")

    second = tmp_path / "b.json"
    second.write_text(json.dumps({"prompt_name": "b"}, ensure_ascii=False), encoding="utf-8")

    snapshot_after = build_directory_snapshot(tmp_path, "*.json")

    assert snapshot_before != snapshot_after


def test_build_file_snapshot_changes_when_results_file_changes(tmp_path: Path) -> None:
    result_file = tmp_path / "run.jsonl"
    result_file.write_text(json.dumps({"case_id": "c1"}, ensure_ascii=False) + "\n", encoding="utf-8")

    snapshot_before = build_file_snapshot(result_file)

    result_file.write_text(
        "\n".join(
            [
                json.dumps({"case_id": "c1"}, ensure_ascii=False),
                json.dumps({"case_id": "c2"}, ensure_ascii=False),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    snapshot_after = build_file_snapshot(result_file)

    assert snapshot_before != snapshot_after


def test_build_case_comparison_text_renders_context_and_model_outputs() -> None:
    case_rows = [
        (
            FactRunSummary("a", "a.json", Path("a.json"), "fact_v1", "gpt-4o-mini", "pair_slice", 1, "a.jsonl"),
            {"facts": ["Name is John", "Lives in Shanghai"]},
        ),
        (
            FactRunSummary("b", "b.json", Path("b.json"), "fact_v1", "gpt-5-mini", "pair_slice", 1, "b.jsonl"),
            {"facts": []},
        ),
    ]

    text = build_case_comparison_text("user: hi", case_rows)

    assert "上下文:" in text
    assert "user: hi" in text
    assert "gpt-4o-mini提取结果:" in text
    assert "- Name is John" in text
    assert "gpt-5-mini提取结果:" in text
    assert "无提取结果" in text


def test_sample_case_ids_is_stable_with_seed() -> None:
    case_ids = ["c1", "c2", "c3", "c4", "c5"]

    sampled = sample_case_ids(case_ids, sample_size=3, shuffle_seed=11)

    assert sampled == random.Random(11).sample(case_ids, k=3)


def test_build_export_text_for_case_ids_renders_multiple_cases() -> None:
    rows_by_file = {
        "a.json": [
            {"case_id": "c1", "input_text": "user: hello", "facts": ["Name is John"]},
            {"case_id": "c2", "input_text": "user: bye", "facts": ["Lives in Shanghai"]},
        ],
        "b.json": [
            {"case_id": "c1", "input_text": "user: hello", "facts": ["Likes jazz"]},
            {"case_id": "c2", "input_text": "user: bye", "facts": []},
        ],
    }
    selected_summaries = [
        FactRunSummary("a", "a.json", Path("a.json"), "fact_v1", "gpt-4o-mini", "pair_slice", 2, "a.jsonl"),
        FactRunSummary("b", "b.json", Path("b.json"), "fact_v1", "gpt-5-mini", "pair_slice", 2, "b.jsonl"),
    ]

    text = build_export_text_for_case_ids(["c2", "c1"], selected_summaries, rows_by_file)

    assert "===== CASE: c2 =====" in text
    assert "===== CASE: c1 =====" in text
    assert "上下文:\nuser: bye" in text
    assert "gpt-4o-mini提取结果:" in text
    assert "gpt-5-mini提取结果:" in text
