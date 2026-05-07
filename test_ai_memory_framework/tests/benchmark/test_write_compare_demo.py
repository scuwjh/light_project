from __future__ import annotations

from pathlib import Path

from src.write_compare_demo import (
    build_comparison_buckets,
    build_conversation_run_view,
    discover_write_run_files,
)


def _case(turn_texts: list[tuple[str, str]]) -> dict:
    return {
        "conversation_id": "conv-1",
        "train_turns": [
            {
                "turn_id": f"turn-{index}",
                "turn_index": index,
                "role": role,
                "content": content,
            }
            for index, (role, content) in enumerate(turn_texts)
        ],
    }


def test_discover_write_run_files_returns_sorted_metadata(tmp_path: Path) -> None:
    first = tmp_path / "b.json"
    first.write_text(
        '{"framework":"memu","model_name":"gpt-4o-mini","ingest_mode":"pair_slice","run_label":"b"}',
        encoding="utf-8",
    )
    second = tmp_path / "a.json"
    second.write_text(
        '{"framework":"mem0","model_name":"gpt-5-mini","ingest_mode":"window_10","run_label":"a"}',
        encoding="utf-8",
    )

    results = discover_write_run_files(tmp_path)

    assert [item.file_name for item in results] == ["a.json", "b.json"]
    assert results[0].framework == "mem0"
    assert results[0].model_name == "gpt-5-mini"
    assert results[0].ingest_mode == "window_10"



def test_build_conversation_run_view_extracts_event_ranges_and_memories() -> None:
    case = _case(
        [
            ("user", "u1"),
            ("assistant", "a1"),
            ("user", "u2"),
            ("assistant", "a2"),
        ]
    )
    run_payload = {
        "framework": "mem0",
        "model_name": "gpt-4o-mini",
        "ingest_mode": "pair_slice",
        "run_label": "demo",
        "conversation_results": [
            {
                "conversation_id": "conv-1",
                "write_events": [
                    {
                        "sequence": 1,
                        "messages": [
                            {"role": "user", "content": "u1"},
                            {"role": "assistant", "content": "a1"},
                        ],
                        "response": {"results": []},
                        "status": "ok",
                    },
                    {
                        "sequence": 2,
                        "messages": [
                            {"role": "user", "content": "u2"},
                            {"role": "assistant", "content": "a2"},
                        ],
                        "response": {"results": [{"memory": "Banita likes Milan", "event": "ADD"}]},
                        "status": "ok",
                    },
                ],
                "stored_memory_snapshot": [{"memory": "Banita likes Milan"}],
            }
        ],
    }

    view = build_conversation_run_view(
        source_path=Path("outputs/bench/write_runs/mem0.json"),
        run_payload=run_payload,
        case=case,
    )

    assert view.framework == "mem0"
    assert len(view.events) == 2
    assert view.events[0].start_turn_index == 0
    assert view.events[0].end_turn_index == 1
    assert view.events[1].start_turn_index == 2
    assert view.events[1].end_turn_index == 3
    assert view.events[1].memory_items[0].content == "Banita likes Milan"
    assert view.snapshot_items[0].content == "Banita likes Milan"


def test_build_conversation_run_view_keeps_mem0_update_previous_memory() -> None:
    case = _case(
        [
            ("user", "u1"),
            ("assistant", "a1"),
        ]
    )
    run_payload = {
        "framework": "mem0",
        "model_name": "gpt-4o-mini",
        "ingest_mode": "pair_slice",
        "run_label": "demo",
        "conversation_results": [
            {
                "conversation_id": "conv-1",
                "write_events": [
                    {
                        "sequence": 1,
                        "messages": [
                            {"role": "user", "content": "u1"},
                            {"role": "assistant", "content": "a1"},
                        ],
                        "response": {
                            "results": [
                                {
                                    "memory": "User's name is Banita",
                                    "event": "UPDATE",
                                    "previous_memory": "Name is Banita",
                                }
                            ]
                        },
                        "status": "ok",
                    }
                ],
                "stored_memory_snapshot": [],
            }
        ],
    }

    view = build_conversation_run_view(
        source_path=Path("outputs/bench/write_runs/mem0.json"),
        run_payload=run_payload,
        case=case,
    )

    assert view.events[0].memory_items[0].title == "UPDATE"
    assert view.events[0].memory_items[0].content == "User's name is Banita"
    assert view.events[0].memory_items[0].previous_content == "Name is Banita"


def test_build_comparison_buckets_aligns_other_files_by_turn_overlap() -> None:
    case = _case(
        [
            ("user", "u1"),
            ("assistant", "a1"),
            ("user", "u2"),
            ("assistant", "a2"),
            ("user", "u3"),
            ("assistant", "a3"),
        ]
    )
    anchor_view = build_conversation_run_view(
        source_path=Path("outputs/bench/write_runs/mem0.json"),
        run_payload={
            "framework": "mem0",
            "model_name": "gpt-4o-mini",
            "ingest_mode": "pair_slice",
            "run_label": "anchor",
            "conversation_results": [
                {
                    "conversation_id": "conv-1",
                    "write_events": [
                        {
                            "sequence": 1,
                            "messages": [{"role": "user", "content": "u1"}, {"role": "assistant", "content": "a1"}],
                            "response": {"results": [{"memory": "m1"}]},
                        },
                        {
                            "sequence": 2,
                            "messages": [{"role": "user", "content": "u2"}, {"role": "assistant", "content": "a2"}],
                            "response": {"results": [{"memory": "m2"}]},
                        },
                        {
                            "sequence": 3,
                            "messages": [{"role": "user", "content": "u3"}, {"role": "assistant", "content": "a3"}],
                            "response": {"results": [{"memory": "m3"}]},
                        },
                    ],
                }
            ],
        },
        case=case,
    )
    memos_view = build_conversation_run_view(
        source_path=Path("outputs/bench/write_runs/memos.json"),
        run_payload={
            "framework": "memos",
            "model_name": "gpt-4o-mini",
            "ingest_mode": "pair_slice",
            "run_label": "memos",
            "conversation_results": [
                {
                    "conversation_id": "conv-1",
                    "write_events": [
                        {
                            "batch_index": 1,
                            "messages": [
                                {"role": "user", "content": "u1"},
                                {"role": "assistant", "content": "a1"},
                                {"role": "user", "content": "u2"},
                                {"role": "assistant", "content": "a2"},
                            ],
                            "response": {"data": [{"memory": "batch-1"}]},
                        },
                        {
                            "batch_index": 2,
                            "messages": [
                                {"role": "user", "content": "u3"},
                                {"role": "assistant", "content": "a3"},
                            ],
                            "response": {"data": [{"memory": "batch-2"}]},
                        },
                    ],
                }
            ],
        },
        case=case,
    )

    buckets = build_comparison_buckets(
        run_views=[anchor_view, memos_view],
        anchor_file_key=anchor_view.file_key,
        group_size=2,
    )

    assert len(buckets) == 2
    assert [turn["content"] for turn in buckets[0].context_turns] == ["u1", "a1", "u2", "a2"]
    assert buckets[0].per_file[anchor_view.file_key].event_count == 2
    assert buckets[0].per_file[memos_view.file_key].event_count == 1
    assert buckets[0].per_file[memos_view.file_key].memory_items[0].content == "batch-1"
    assert [turn["content"] for turn in buckets[1].context_turns] == ["u3", "a3"]



def test_build_conversation_run_view_extracts_evermemos_and_memu_snapshot_items() -> None:
    case = _case([("user", "u1")])
    ever_view = build_conversation_run_view(
        source_path=Path("outputs/bench/write_runs/ever.json"),
        run_payload={
            "framework": "evermemos",
            "model_name": "gpt-4o-mini",
            "ingest_mode": "pair_slice",
            "run_label": "ever",
            "conversation_results": [
                {
                    "conversation_id": "conv-1",
                    "write_events": [{"role": "user", "content": "u1"}],
                    "stored_memory_snapshot": {
                        "result": {
                            "memories": [
                                {
                                    "title": "Episode A",
                                    "summary": "summary-a",
                                    "episode": "episode-a",
                                }
                            ]
                        }
                    },
                }
            ],
        },
        case=case,
    )
    memu_view = build_conversation_run_view(
        source_path=Path("outputs/bench/write_runs/memu.json"),
        run_payload={
            "framework": "memu",
            "model_name": "gpt-4o-mini",
            "ingest_mode": "pair_slice",
            "run_label": "memu",
            "conversation_results": [
                {
                    "conversation_id": "conv-1",
                    "write_events": [{"messages": [{"role": "user", "content": "u1"}]}],
                    "stored_memory_snapshot": {
                        "categories": [
                            {"name": "personal_info", "summary": "- Name is Banita"},
                        ]
                    },
                }
            ],
        },
        case=case,
    )

    assert ever_view.snapshot_items[0].title == "Episode A"
    assert ever_view.snapshot_items[0].content == "summary-a"
    assert memu_view.snapshot_items[0].title == "personal_info"
    assert memu_view.snapshot_items[0].content == "- Name is Banita"
