from __future__ import annotations

import time

from src.benchmark_pipeline import build_query_payload, run_retrieve_pass, run_write_pass


def test_query_only_mode_uses_current_turn_text_only() -> None:
    payload = build_query_payload(
        query_mode="query_only",
        query_turn={"role": "user", "content": "current"},
        ctx_window=[{"role": "assistant", "content": "ctx"}],
    )

    assert payload["query_text"] == "current"


def test_ctx_plus_query_mode_includes_ctx_and_query() -> None:
    payload = build_query_payload(
        query_mode="ctx_plus_query",
        query_turn={"role": "user", "content": "current"},
        ctx_window=[{"role": "assistant", "content": "ctx"}],
    )

    assert "CTX:" in payload["query_text"]
    assert "QUERY:" in payload["query_text"]


def test_failed_retrieval_keeps_request_payload_and_error() -> None:
    class FailingAdapter:
        framework = "mem0"

        def check_ready(self) -> None:
            return None

        def retrieve(self, runtime_record, request_payload):  # noqa: ANN001
            raise RuntimeError("boom")

    results = run_retrieve_pass(
        cases=[
            {
                "conversation_id": "conv-1",
                "turns": [
                    {"turn_id": "t1", "turn_index": 0, "role": "user", "content": "ctx"},
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
                "query_turns": [
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
            }
        ],
        write_result={
            "framework": "mem0",
            "conversation_results": [{"conversation_id": "conv-1", "runtime_user_id": "u1"}],
        },
        adapter=FailingAdapter(),
        query_mode="query_only",
        limit=5,
    )

    result = results[0]["query_results"][0]
    assert result["request_payload"]["query"] == "current"
    assert result["error"]["message"] == "boom"


def test_evermemos_grouped_search_response_is_flattened_into_hits() -> None:
    class EverMemOSAdapterStub:
        framework = "evermemos"

        def check_ready(self) -> None:
            return None

        def retrieve(self, runtime_record, request_payload):  # noqa: ANN001
            return {
                "status": "ok",
                "result": {
                    "memories": [
                        {
                            runtime_record["group_id"]: [
                                {
                                    "id": "mem-1",
                                    "subject": "March relationship concern",
                                    "summary": "User said things were not going well since March.",
                                    "episode": "On March 29, 2022 the user said the relationship had not been going well since March.",
                                    "memcell_event_id_list": ["mc-1"],
                                    "memory_type": "episodic_memory",
                                }
                            ]
                        }
                    ],
                    "scores": [{runtime_record["group_id"]: [0.91]}],
                    "original_data": [
                        {
                            runtime_record["group_id"]: [
                                {
                                    "speaker_name": "User",
                                    "speaker_id": "User",
                                    "content": "I want to know about my love relationships",
                                }
                            ]
                        }
                    ],
                },
            }

    results = run_retrieve_pass(
        cases=[
            {
                "conversation_id": "conv-1",
                "turns": [
                    {"turn_id": "t1", "turn_index": 0, "role": "user", "content": "ctx"},
                    {
                        "turn_id": "t2",
                        "turn_index": 1,
                        "role": "user",
                        "content": "I afford a lot nowadays since march",
                    },
                ],
                "query_turns": [
                    {
                        "turn_id": "t2",
                        "turn_index": 1,
                        "role": "user",
                        "content": "I afford a lot nowadays since march",
                    }
                ],
            }
        ],
        write_result={
            "framework": "evermemos",
            "conversation_results": [{"conversation_id": "conv-1", "group_id": "group-1"}],
        },
        adapter=EverMemOSAdapterStub(),
        query_mode="query_only",
        limit=5,
    )

    result = results[0]["query_results"][0]["response_items"]
    assert len(result) == 1
    assert result[0]["title"] == "March relationship concern"
    assert "since March" in result[0]["content"]
    assert result[0]["episode"].startswith("On March 29, 2022")
    assert result[0]["score"] == 0.91
    assert result[0]["memcell"]["event_ids"] == ["mc-1"]
    assert result[0]["memcell"]["original_data"][0]["speaker_name"] == "User"


def test_memu_request_payload_keeps_runtime_scope_and_response_is_normalized() -> None:
    class MemUAdapterStub:
        framework = "memu"

        def check_ready(self) -> None:
            return None

        def retrieve(self, runtime_record, request_payload):  # noqa: ANN001
            assert request_payload["user_id"] == runtime_record["runtime_user_id"]
            assert request_payload["agent_id"] == runtime_record["runtime_agent_id"]
            return {
                "results": [
                    {
                        "memory_type": "category",
                        "title": "relationship_status",
                        "content": "User discussed a relationship problem.",
                        "score": 0.88,
                    }
                ]
            }

    results = run_retrieve_pass(
        cases=[
            {
                "conversation_id": "conv-1",
                "turns": [
                    {"turn_id": "t1", "turn_index": 0, "role": "user", "content": "ctx"},
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
                "query_turns": [
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
            }
        ],
        write_result={
            "framework": "memu",
            "conversation_results": [
                {
                    "conversation_id": "conv-1",
                    "runtime_user_id": "memu_user_1",
                    "runtime_agent_id": "memu_agent_1",
                }
            ],
        },
        adapter=MemUAdapterStub(),
        query_mode="query_only",
        limit=5,
    )

    result = results[0]["query_results"][0]
    assert result["request_payload"]["user_id"] == "memu_user_1"
    assert result["request_payload"]["agent_id"] == "memu_agent_1"
    assert result["response_items"][0]["title"] == "relationship_status"
    assert result["response_items"][0]["content"] == "User discussed a relationship problem."


def test_memos_request_payload_keeps_runtime_scope_and_response_is_normalized() -> None:
    class MemOSAdapterStub:
        framework = "memos"

        def check_ready(self) -> None:
            return None

        def retrieve(self, runtime_record, request_payload):  # noqa: ANN001
            assert request_payload["user_id"] == runtime_record["runtime_user_id"]
            assert request_payload["session_id"] == runtime_record["runtime_session_id"]
            assert request_payload["mem_cube_id"] == runtime_record["mem_cube_id"]
            return {
                "results": [
                    {
                        "title": "text_mem",
                        "content": "User likes strawberries.",
                        "score": 0.82,
                        "memory_type": "text_mem",
                    }
                ]
            }

    results = run_retrieve_pass(
        cases=[
            {
                "conversation_id": "conv-1",
                "turns": [
                    {"turn_id": "t1", "turn_index": 0, "role": "user", "content": "ctx"},
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
                "query_turns": [
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
            }
        ],
        write_result={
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
        adapter=MemOSAdapterStub(),
        query_mode="query_only",
        limit=5,
    )

    result = results[0]["query_results"][0]
    assert result["request_payload"]["user_id"] == "memos_user_1"
    assert result["request_payload"]["session_id"] == "memos_session_1"
    assert result["request_payload"]["mem_cube_id"] == "default_cube__bench_a"
    assert result["response_items"][0]["content"] == "User likes strawberries."


def test_zep_request_payload_uses_session_scope_and_response_is_normalized() -> None:
    class ZepAdapterStub:
        framework = "zep"

        def check_ready(self) -> None:
            return None

        def retrieve(self, runtime_record, request_payload):  # noqa: ANN001
            assert request_payload["session_id"] == runtime_record["session_id"]
            assert request_payload["user_id"] == runtime_record["runtime_user_id"]
            return {
                "results": [
                    {
                        "title": "fact",
                        "content": "User likes strawberries.",
                        "score": 0.9,
                        "memory_type": "fact",
                    }
                ]
            }

    results = run_retrieve_pass(
        cases=[
            {
                "conversation_id": "conv-1",
                "turns": [
                    {"turn_id": "t1", "turn_index": 0, "role": "user", "content": "ctx"},
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
                "query_turns": [
                    {"turn_id": "t2", "turn_index": 1, "role": "user", "content": "current"},
                ],
            }
        ],
        write_result={
            "framework": "zep",
            "conversation_results": [
                {
                    "conversation_id": "conv-1",
                    "runtime_user_id": "zep_user_1",
                    "session_id": "zep_session_1",
                }
            ],
        },
        adapter=ZepAdapterStub(),
        query_mode="query_only",
        limit=5,
    )

    result = results[0]["query_results"][0]
    assert result["request_payload"]["user_id"] == "zep_user_1"
    assert result["request_payload"]["session_id"] == "zep_session_1"
    assert result["response_items"][0]["memory_type"] == "fact"


def test_run_write_pass_supports_concurrent_writes_and_keeps_input_order() -> None:
    class SlowAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "pair_slice"
        run_label = "bench"

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            delay = conversation.get("delay_sec", 0)
            if delay:
                time.sleep(delay)
            return {
                "conversation_id": conversation["conversation_id"],
                "row_index": conversation["source_row_index"],
                "runtime_user_id": f"user_{conversation['conversation_id']}",
                "error_count": 0,
            }

        def capture_write_result(self, runtime_record):  # noqa: ANN001
            return {"stored_memory_snapshot": [{"memory": runtime_record["conversation_id"]}]}

    cases = [
        {"conversation_id": "conv-1", "source_row_index": 1, "delay_sec": 0.15},
        {"conversation_id": "conv-2", "source_row_index": 2, "delay_sec": 0.01},
        {"conversation_id": "conv-3", "source_row_index": 3, "delay_sec": 0.05},
    ]

    summary = run_write_pass(cases, SlowAdapter(), max_workers=3)

    assert [item["conversation_id"] for item in summary["conversation_results"]] == ["conv-1", "conv-2", "conv-3"]
    assert summary["conversation_results"][0]["stored_memory_snapshot"][0]["memory"] == "conv-1"
    assert summary["errors"] == []


def test_run_write_pass_keeps_running_when_snapshot_fails() -> None:
    class SnapshotFailingAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "window_10"
        run_label = "bench"

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            return {
                "conversation_id": conversation["conversation_id"],
                "row_index": conversation["source_row_index"],
                "runtime_user_id": f"user_{conversation['conversation_id']}",
                "error_count": 0,
            }

        def capture_write_result(self, runtime_record):  # noqa: ANN001
            if runtime_record["conversation_id"] == "conv-2":
                raise RuntimeError("snapshot boom")
            return {"stored_memory_snapshot": [{"memory": runtime_record["conversation_id"]}]}

    summary = run_write_pass(
        [
            {"conversation_id": "conv-1", "source_row_index": 1},
            {"conversation_id": "conv-2", "source_row_index": 2},
        ],
        SnapshotFailingAdapter(),
        max_workers=2,
    )

    assert [item["conversation_id"] for item in summary["conversation_results"]] == ["conv-1", "conv-2"]
    assert summary["conversation_results"][1]["post_error_count"] == 1
    assert "snapshot boom" in summary["conversation_results"][1]["post_errors"][0]
    assert summary["errors"][0]["conversation_id"] == "conv-2"


def test_run_write_pass_keeps_running_when_write_raises() -> None:
    class WriteFailingAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "window_10"
        run_label = "bench"

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            if conversation["conversation_id"] == "conv-2":
                raise RuntimeError("write boom")
            return {
                "conversation_id": conversation["conversation_id"],
                "row_index": conversation["source_row_index"],
                "runtime_user_id": f"user_{conversation['conversation_id']}",
                "error_count": 0,
            }

    summary = run_write_pass(
        [
            {"conversation_id": "conv-1", "source_row_index": 1},
            {"conversation_id": "conv-2", "source_row_index": 2},
        ],
        WriteFailingAdapter(),
        max_workers=2,
    )

    assert [item["conversation_id"] for item in summary["conversation_results"]] == ["conv-1", "conv-2"]
    assert summary["conversation_results"][1]["error_count"] == 1
    assert "write boom" in summary["conversation_results"][1]["errors"][0]
    assert summary["errors"][0]["conversation_id"] == "conv-2"
