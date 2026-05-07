from __future__ import annotations

import json

from src.retrieval_strategies.s1_raw_user_turn import RawUserTurnStrategy
from src.retrieval_strategies.s3_assistant_turn_probe import AssistantTurnProbeStrategy
from src.runners.retrieval_runner import normalize_response_item, run_retrieval_matrix


def test_normalize_response_item_keeps_required_fields() -> None:
    result = normalize_response_item(
        {"memory": "hello", "score": 0.9, "metadata": {"title": "Greeting"}},
        rank=1,
    )

    assert result["rank"] == 1
    assert result["title"] == "Greeting"
    assert result["content"] == "hello"
    assert result["score"] == 0.9
    assert result["raw_item"]["memory"] == "hello"


def test_retrieval_runner_emits_one_file_per_strategy_x_experiment_unit(tmp_path) -> None:
    conversation_splits_path = tmp_path / "conversation_splits.json"
    write_runs_dir = tmp_path / "write_runs"
    output_dir = tmp_path / "outputs"
    conversation_splits = {
        "conversations": [
            {
                "conversation_id": "conv-1",
                "turns": [
                    {"turn_id": "t1", "turn_index": 0, "role": "user", "content": "ctx"},
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "q1"},
                    {"turn_id": "t3", "turn_index": 2, "role": "assistant", "content": "a1"},
                ],
                "query_turns": [
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "q1"},
                    {"turn_id": "t3", "turn_index": 2, "role": "assistant", "content": "a1"},
                ],
            }
        ]
    }
    write_run = {
        "experiment_unit": "mem0__gpt-4o-mini__user_only",
        "framework": "mem0",
        "conversation_results": [
            {"conversation_id": "conv-1", "runtime_user_id": "u1"},
        ],
    }
    conversation_splits_path.write_text(json.dumps(conversation_splits, ensure_ascii=False), encoding="utf-8")
    write_runs_dir.mkdir(parents=True)
    (write_runs_dir / "mem0__gpt-4o-mini__user_only.json").write_text(
        json.dumps(write_run, ensure_ascii=False),
        encoding="utf-8",
    )

    run_retrieval_matrix(
        conversation_splits_path=conversation_splits_path,
        write_runs_dir=write_runs_dir,
        output_dir=output_dir,
        strategies=[RawUserTurnStrategy(), AssistantTurnProbeStrategy()],
        executor=lambda framework, request_payload, runtime_record: {"results": [{"memory": "match", "score": 0.8}]},
    )

    assert (output_dir / "retrieval_runs" / "s1_raw_user_turn" / "mem0__gpt-4o-mini__user_only.json").exists()
    assert (output_dir / "retrieval_runs" / "s3_assistant_turn_probe" / "mem0__gpt-4o-mini__user_only.json").exists()


def test_failed_retrieval_still_records_error_and_request_payload(tmp_path) -> None:
    conversation_splits_path = tmp_path / "conversation_splits.json"
    write_runs_dir = tmp_path / "write_runs"
    output_dir = tmp_path / "outputs"
    conversation_splits_path.write_text(
        json.dumps(
            {
                "conversations": [
                    {
                        "conversation_id": "conv-1",
                        "turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                        "query_turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    write_runs_dir.mkdir(parents=True)
    (write_runs_dir / "mem0__gpt-4o-mini__user_only.json").write_text(
        json.dumps(
            {
                "experiment_unit": "mem0__gpt-4o-mini__user_only",
                "framework": "mem0",
                "conversation_results": [{"conversation_id": "conv-1", "runtime_user_id": "u1"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    run_retrieval_matrix(
        conversation_splits_path=conversation_splits_path,
        write_runs_dir=write_runs_dir,
        output_dir=output_dir,
        strategies=[RawUserTurnStrategy()],
        executor=lambda framework, request_payload, runtime_record: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    payload = json.loads(
        (output_dir / "retrieval_runs" / "s1_raw_user_turn" / "mem0__gpt-4o-mini__user_only.json").read_text(
            encoding="utf-8"
        )
    )
    assert payload["error_count"] == 1
    record = payload["results"][0]
    assert record["request_payload"]["query"] == "q1"
    assert record["error"]["message"] == "boom"


def test_retrieval_runner_supports_memu_request_scope(tmp_path) -> None:
    conversation_splits_path = tmp_path / "conversation_splits.json"
    write_runs_dir = tmp_path / "write_runs"
    output_dir = tmp_path / "outputs"
    conversation_splits_path.write_text(
        json.dumps(
            {
                "conversations": [
                    {
                        "conversation_id": "conv-1",
                        "turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                        "query_turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    write_runs_dir.mkdir(parents=True)
    (write_runs_dir / "memu__gpt-4o-mini__pair_slice.json").write_text(
        json.dumps(
            {
                "experiment_unit": "memu__gpt-4o-mini__pair_slice",
                "framework": "memu",
                "conversation_results": [
                    {
                        "conversation_id": "conv-1",
                        "runtime_user_id": "memu_user_1",
                        "runtime_agent_id": "memu_agent_1",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    run_retrieval_matrix(
        conversation_splits_path=conversation_splits_path,
        write_runs_dir=write_runs_dir,
        output_dir=output_dir,
        strategies=[RawUserTurnStrategy()],
        executor=lambda framework, request_payload, runtime_record: {
            "results": [
                {
                    "memory": "match",
                    "score": 0.8,
                    "metadata": {"title": request_payload["user_id"]},
                }
            ]
        },
    )

    payload = json.loads(
        (output_dir / "retrieval_runs" / "s1_raw_user_turn" / "memu__gpt-4o-mini__pair_slice.json").read_text(
            encoding="utf-8"
        )
    )
    record = payload["results"][0]
    assert record["request_payload"]["user_id"] == "memu_user_1"
    assert record["request_payload"]["agent_id"] == "memu_agent_1"
    assert record["response_items"][0]["title"] == "memu_user_1"


def test_retrieval_runner_supports_memos_request_scope(tmp_path) -> None:
    conversation_splits_path = tmp_path / "conversation_splits.json"
    write_runs_dir = tmp_path / "write_runs"
    output_dir = tmp_path / "outputs"
    conversation_splits_path.write_text(
        json.dumps(
            {
                "conversations": [
                    {
                        "conversation_id": "conv-1",
                        "turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                        "query_turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    write_runs_dir.mkdir(parents=True)
    (write_runs_dir / "memos__gpt-4o-mini__pair_slice.json").write_text(
        json.dumps(
            {
                "experiment_unit": "memos__gpt-4o-mini__pair_slice",
                "framework": "memos",
                "conversation_results": [
                    {
                        "conversation_id": "conv-1",
                        "runtime_user_id": "memos_user_1",
                        "runtime_session_id": "memos_session_1",
                        "mem_cube_id": "default_cube__bench_a",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    run_retrieval_matrix(
        conversation_splits_path=conversation_splits_path,
        write_runs_dir=write_runs_dir,
        output_dir=output_dir,
        strategies=[RawUserTurnStrategy()],
        executor=lambda framework, request_payload, runtime_record: {
            "results": [
                {
                    "memory": "match",
                    "score": 0.8,
                    "metadata": {"title": request_payload["mem_cube_id"]},
                }
            ]
        },
    )

    payload = json.loads(
        (output_dir / "retrieval_runs" / "s1_raw_user_turn" / "memos__gpt-4o-mini__pair_slice.json").read_text(
            encoding="utf-8"
        )
    )
    record = payload["results"][0]
    assert record["request_payload"]["user_id"] == "memos_user_1"
    assert record["request_payload"]["session_id"] == "memos_session_1"
    assert record["request_payload"]["mem_cube_id"] == "default_cube__bench_a"
    assert record["response_items"][0]["title"] == "default_cube__bench_a"


def test_retrieval_runner_supports_zep_request_scope(tmp_path) -> None:
    conversation_splits_path = tmp_path / "conversation_splits.json"
    write_runs_dir = tmp_path / "write_runs"
    output_dir = tmp_path / "outputs"
    conversation_splits_path.write_text(
        json.dumps(
            {
                "conversations": [
                    {
                        "conversation_id": "conv-1",
                        "turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                        "query_turns": [{"turn_id": "t1", "turn_index": 0, "role": "user", "content": "q1"}],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    write_runs_dir.mkdir(parents=True)
    (write_runs_dir / "zep__gpt-4o-mini__pair_slice.json").write_text(
        json.dumps(
            {
                "experiment_unit": "zep__gpt-4o-mini__pair_slice",
                "framework": "zep",
                "conversation_results": [
                    {
                        "conversation_id": "conv-1",
                        "runtime_user_id": "zep_user_1",
                        "session_id": "zep_session_1",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    run_retrieval_matrix(
        conversation_splits_path=conversation_splits_path,
        write_runs_dir=write_runs_dir,
        output_dir=output_dir,
        strategies=[RawUserTurnStrategy()],
        executor=lambda framework, request_payload, runtime_record: {
            "results": [
                {
                    "memory": "match",
                    "score": 0.8,
                    "metadata": {"title": request_payload["session_id"]},
                }
            ]
        },
    )

    payload = json.loads(
        (output_dir / "retrieval_runs" / "s1_raw_user_turn" / "zep__gpt-4o-mini__pair_slice.json").read_text(
            encoding="utf-8"
        )
    )
    record = payload["results"][0]
    assert record["request_payload"]["user_id"] == "zep_user_1"
    assert record["request_payload"]["session_id"] == "zep_session_1"
    assert record["response_items"][0]["title"] == "zep_session_1"
