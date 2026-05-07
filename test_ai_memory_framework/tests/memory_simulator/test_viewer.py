from __future__ import annotations

import json
from pathlib import Path

from src.memory_simulator.viewer import (
    SimulationRunSummary,
    build_default_ai_user_text_ratio,
    build_prompt_library,
    build_memory_diff,
    build_export_text_for_case_ids,
    build_final_memory_snapshot,
    build_round_timeline,
    build_usage_stats,
    build_token_usage_table,
    extract_update_prompt_core,
    estimate_total_token_usage,
    collect_round_ids,
    discover_simulation_run_summaries,
    load_simulation_results,
)


def test_discover_simulation_run_summaries_reads_metadata(tmp_path: Path) -> None:
    summary_file = tmp_path / "run.json"
    summary_file.write_text(
        json.dumps(
            {
                "fact_prompt_name": "fact_v1",
                "update_prompt_name": "official_update",
                "model_name": "gpt-4o-mini",
                "results_file": "results/run.jsonl",
                "result_count": 2,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    summaries = discover_simulation_run_summaries(tmp_path)

    assert len(summaries) == 1
    assert summaries[0].fact_prompt_name == "fact_v1"


def test_collect_round_ids_returns_sorted_unique_round_ids(tmp_path: Path) -> None:
    result_file = tmp_path / "run.jsonl"
    result_file.write_text(
        "\n".join(
            [
                json.dumps({"case_id": "c1", "round_index": 2}, ensure_ascii=False),
                json.dumps({"case_id": "c1", "round_index": 1}, ensure_ascii=False),
                json.dumps({"case_id": "c2", "round_index": 1}, ensure_ascii=False),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    rows = load_simulation_results(result_file)

    assert collect_round_ids(rows, case_id="c1") == [1, 2]


def test_build_memory_diff_detects_added_updated_deleted() -> None:
    memory_before = [
        {"id": "m1", "text": "old fact"},
        {"id": "m2", "text": "keep me"},
        {"id": "m3", "text": "to delete"},
    ]
    memory_after = [
        {"id": "m1", "text": "new fact"},
        {"id": "m2", "text": "keep me"},
        {"id": "m4", "text": "brand new"},
    ]

    diff = build_memory_diff(memory_before, memory_after)

    assert [item["id"] for item in diff["updated"]] == ["m1"]
    assert diff["updated"][0]["before"]["text"] == "old fact"
    assert diff["updated"][0]["after"]["text"] == "new fact"
    assert [item["id"] for item in diff["added"]] == ["m4"]
    assert [item["id"] for item in diff["deleted"]] == ["m3"]


def test_build_memory_diff_ignores_metadata_only_changes() -> None:
    memory_before = [
        {"id": "m1", "text": "same text", "updated_round": 1},
    ]
    memory_after = [
        {"id": "m1", "text": "same text", "updated_round": 2},
    ]

    diff = build_memory_diff(memory_before, memory_after)

    assert diff["updated"] == []
    assert diff["added"] == []
    assert diff["deleted"] == []


def test_build_round_timeline_groups_rows_by_round() -> None:
    rows = [
        {"case_id": "c1", "round_index": 2, "facts": ["b"]},
        {"case_id": "c1", "round_index": 1, "facts": ["a"]},
        {"case_id": "c2", "round_index": 1, "facts": ["other"]},
    ]

    timeline = build_round_timeline(rows, case_id="c1")

    assert [item["round_index"] for item in timeline] == [1, 2]
    assert timeline[0]["row"]["facts"] == ["a"]


def test_build_usage_stats_sums_prompt_completion_and_total_tokens() -> None:
    rows = [
        {"usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}},
        {"usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}},
        {"usage": None},
        {},
    ]

    stats = build_usage_stats(rows)

    assert stats["prompt_tokens"] == 22
    assert stats["completion_tokens"] == 8
    assert stats["total_tokens"] == 30
    assert stats["usage_row_count"] == 2


def test_build_export_text_for_case_ids_includes_all_rounds_and_models(tmp_path: Path) -> None:
    summary_a = SimulationRunSummary(
        file_key="a",
        file_name="a.json",
        path=tmp_path / "a.json",
        fact_prompt_name="v2.2",
        update_prompt_name="official",
        model_name="gpt-4o-mini",
        result_count=2,
        results_file="a.jsonl",
        input_file="input.jsonl",
        data_source="unknown",
        ingest_mode="window_10",
        window_size=10,
    )
    summary_b = SimulationRunSummary(
        file_key="b",
        file_name="b.json",
        path=tmp_path / "b.json",
        fact_prompt_name="v2.2",
        update_prompt_name="official",
        model_name="x-ai/grok-4.1-fast",
        result_count=2,
        results_file="b.jsonl",
        input_file="input.jsonl",
        data_source="unknown",
        ingest_mode="window_10",
        window_size=10,
    )
    rows_by_file = {
        "a.json": [
            {"case_id": "c1", "round_index": 1, "input_text": "round1 ctx", "facts": ["fa"], "actions": [{"event": "ADD", "text": "ma"}]},
            {
                "case_id": "c1",
                "round_index": 2,
                "input_text": "round2 ctx",
                "facts": ["fb"],
                "actions": [{"event": "UPDATE", "text": "mb"}],
                "memory_after": [{"id": "m1", "text": "final-a"}],
            },
        ],
        "b.json": [
            {"case_id": "c1", "round_index": 1, "input_text": "round1 ctx", "facts": ["ga"], "actions": [{"event": "ADD", "text": "na"}]},
            {
                "case_id": "c1",
                "round_index": 2,
                "input_text": "round2 ctx",
                "facts": ["gb"],
                "actions": [{"event": "UPDATE", "text": "nb"}],
                "memory_after": [{"id": "m1", "text": "final-b"}],
            },
        ],
    }

    export_text = build_export_text_for_case_ids(["c1"], [summary_a, summary_b], rows_by_file)

    assert "===== CASE: c1 =====" in export_text
    assert "===== ROUND: 1 =====" in export_text
    assert "===== ROUND: 2 =====" in export_text
    assert "上下文:" in export_text
    assert "gpt-4o-mini" in export_text
    assert "x-ai/grok-4.1-fast" in export_text
    assert "===== FINAL MEMORY =====" in export_text
    assert "final-a" in export_text
    assert "final-b" in export_text


def test_build_final_memory_snapshot_returns_last_round_memory_after() -> None:
    rows = [
        {"case_id": "c1", "round_index": 1, "memory_after": [{"id": "m1", "text": "a"}]},
        {"case_id": "c1", "round_index": 3, "memory_after": [{"id": "m1", "text": "b"}, {"id": "m2", "text": "c"}]},
        {"case_id": "c1", "round_index": 2, "memory_after": [{"id": "m1", "text": "mid"}]},
    ]

    snapshot = build_final_memory_snapshot(rows, case_id="c1")

    assert snapshot["round_index"] == 3
    assert snapshot["memories"] == [{"id": "m1", "text": "b"}, {"id": "m2", "text": "c"}]


def test_build_token_usage_table_aggregates_prompt_update_model_metrics(tmp_path: Path) -> None:
    summary = SimulationRunSummary(
        file_key="a",
        file_name="a.json",
        path=tmp_path / "a.json",
        fact_prompt_name="v2.2",
        update_prompt_name="official",
        model_name="gpt-4o-mini",
        result_count=3,
        results_file="a.jsonl",
        input_file="input.jsonl",
        data_source="unknown",
        ingest_mode="window_10",
        window_size=10,
    )
    rows_by_file = {
        "a.json": [
            {
                "case_id": "c1",
                "round_index": 1,
                "messages": [
                    {"role": "user", "content": "hello"},
                    {"role": "assistant", "content": "world!"},
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                "error": "",
            },
            {
                "case_id": "c1",
                "round_index": 2,
                "messages": [
                    {"role": "user", "content": "foo"},
                    {"role": "assistant", "content": "barbaz"},
                ],
                "usage": {"prompt_tokens": 80, "completion_tokens": 10, "total_tokens": 90},
                "error": "",
            },
            {
                "case_id": "c2",
                "round_index": 1,
                "messages": [
                    {"role": "user", "content": "skip"},
                ],
                "usage": {"prompt_tokens": 60, "completion_tokens": 0, "total_tokens": 60},
                "error": "boom",
            },
        ]
    }

    table = build_token_usage_table([summary], rows_by_file)

    assert len(table) == 1
    row = table[0]
    assert row["fact_prompt_name"] == "v2.2"
    assert row["update_prompt_name"] == "official"
    assert row["model_name"] == "gpt-4o-mini"
    assert row["round_count"] == 3
    assert row["case_count"] == 2
    assert row["error_count"] == 1
    assert row["prompt_tokens"] == 240
    assert row["completion_tokens"] == 30
    assert row["total_tokens"] == 270
    assert row["avg_total_tokens_per_round"] == 90.0
    assert row["avg_total_tokens_per_case"] == 135.0
    assert row["avg_messages_per_round"] == 5 / 3
    assert row["avg_ai_user_ratio"] == 2 / 3
    assert row["avg_ai_user_text_ratio"] == 1.0


def test_build_default_ai_user_text_ratio_uses_text_lengths() -> None:
    rows_by_file = {
        "a.json": [
            {
                "messages": [
                    {"role": "user", "content": "hi"},
                    {"role": "assistant", "content": "long reply"},
                    {"role": "assistant", "content": "much longer"},
                ]
            },
            {
                "messages": [
                    {"role": "user", "content": "tiny"},
                    {"role": "user", "content": "small"},
                    {"role": "assistant", "content": "medium"},
                ]
            },
        ]
    }

    ratio = build_default_ai_user_text_ratio(rows_by_file)

    assert ratio == 27 / 11


def test_estimate_total_token_usage_projects_messages_rounds_and_tokens() -> None:
    token_row = {
        "avg_messages_per_round": 10.0,
        "avg_prompt_tokens_per_round": 900.0,
        "avg_completion_tokens_per_round": 100.0,
        "avg_total_tokens_per_round": 1000.0,
        "avg_ai_user_ratio": 1.0,
        "avg_ai_user_text_ratio": 1.0,
        "avg_user_chars_per_message": 50.0,
        "avg_ai_chars_per_message": 150.0,
    }

    estimate = estimate_total_token_usage(
        token_row,
        ai_user_text_ratio=3.0,
        total_message_count=400,
        conversation_count=20,
    )

    assert estimate["estimated_user_messages"] == 100.0
    assert estimate["estimated_ai_messages"] == 300.0
    assert estimate["estimated_round_count"] == 40.0
    assert estimate["estimated_messages_per_conversation"] == 20.0
    assert estimate["estimated_rounds_per_conversation"] == 2.0
    assert estimate["ratio_scale"] == 1.25
    assert estimate["estimated_prompt_tokens"] == 45000.0
    assert estimate["estimated_completion_tokens"] == 4000.0
    assert estimate["estimated_total_tokens"] == 49000.0


def test_extract_update_prompt_core_returns_custom_prompt_only() -> None:
    full_prompt = """You are a smart memory manager.

Below is the current content of my memory which I have collected till now. You have to update it in the following format only:

```
[{"id": "1", "text": "old"}]
```

The new retrieved facts are mentioned in the triple backticks. You have to analyze the new retrieved facts and determine whether these facts should be added, updated, or deleted in the memory.

```
["new fact"]
```

You must return your response in the following JSON structure only:
{
  "memory": []
}
"""

    core = extract_update_prompt_core(full_prompt)

    assert core == "You are a smart memory manager."


def test_build_prompt_library_collects_fact_and_update_prompt_views(tmp_path: Path) -> None:
    fact_prompt = tmp_path / "fact_v2.txt"
    fact_prompt.write_text("FACT PROMPT BODY", encoding="utf-8")
    summary = SimulationRunSummary(
        file_key="a",
        file_name="a.json",
        path=tmp_path / "a.json",
        fact_prompt_name="v2.2",
        update_prompt_name="mem0_official_update",
        model_name="gpt-4o-mini",
        result_count=1,
        results_file="a.jsonl",
        input_file="input.jsonl",
        data_source="unknown",
        ingest_mode="window_10",
        window_size=10,
    )
    rows_by_file = {
        "a.json": [
            {
                "fact_prompt_name": "v2.2",
                "fact_prompt_file": fact_prompt.as_posix(),
                "update_prompt_name": "mem0_official_update",
                "update_prompt_file": "prompts/update_lab/mem0_official_update.txt",
                "update_prompt_text": "CUSTOM UPDATE\n\nCurrent memory is empty.\n\nThe new retrieved facts are mentioned in the triple backticks.",
            }
        ]
    }

    library = build_prompt_library([summary], rows_by_file)

    assert len(library) == 1
    entry = library[0]
    assert entry["fact_prompt_name"] == "v2.2"
    assert entry["update_prompt_name"] == "mem0_official_update"
    assert entry["fact_prompt_text"] == "FACT PROMPT BODY"
    assert entry["update_prompt_core_text"] == "CUSTOM UPDATE"
    assert "Current memory is empty." in entry["update_prompt_full_text"]
