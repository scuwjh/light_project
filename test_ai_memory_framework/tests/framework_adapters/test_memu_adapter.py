from __future__ import annotations

import itertools
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.framework_adapters.memu_adapter import MemUAdapter


class FakeResponse:
    def __init__(self, payload, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"http {self.status_code}")


class RecordingRequests:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None, dict | None]] = []
        self.status_calls = 0

    def get(self, url, params=None, timeout=None):  # noqa: ANN001
        self.calls.append(("GET", url, params, None))
        if url.endswith("/"):
            return FakeResponse({"message": "Hello MemU user!"})
        if "/memorize/status/" in url:
            self.status_calls += 1
            status = "RUNNING" if self.status_calls == 1 else "COMPLETED"
            return FakeResponse({"status": "success", "result": {"task_id": "memorize-1", "status": status}})
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url, json=None, params=None, timeout=None):  # noqa: ANN001,A002
        self.calls.append(("POST", url, params, json))
        if url.endswith("/memorize"):
            return FakeResponse(
                {
                    "status": "success",
                    "result": {
                        "task_id": "memorize-1",
                        "status": "PENDING",
                        "message": "submitted",
                    },
                }
            )
        if url.endswith("/categories"):
            return FakeResponse(
                {
                    "status": "success",
                    "result": {
                        "categories": [
                            {
                                "name": "relationship_status",
                                "description": "Relationship memory",
                                "user_id": json["user_id"],
                                "agent_id": json.get("agent_id"),
                                "summary": "User discussed a relationship problem.",
                            }
                        ]
                    },
                }
            )
        if url.endswith("/retrieve"):
            return FakeResponse(
                {
                    "status": "success",
                    "result": {
                        "categories": [{"name": "relationship_status", "summary": "summary text", "score": 0.8}],
                        "items": [{"memory": "item text", "score": 0.7}],
                        "resources": [{"content": "resource text", "score": 0.6}],
                    },
                }
            )
        raise AssertionError(f"unexpected POST {url}")


class TimeoutThenCompleteRequests(RecordingRequests):
    def __init__(self) -> None:
        super().__init__()
        self.status_sequence = ["RUNNING", "RUNNING", "COMPLETED"]

    def get(self, url, params=None, timeout=None):  # noqa: ANN001
        self.calls.append(("GET", url, params, None))
        if url.endswith("/"):
            return FakeResponse({"message": "Hello MemU user!"})
        if "/memorize/status/" in url:
            status = self.status_sequence.pop(0)
            return FakeResponse({"status": "success", "result": {"task_id": "memorize-1", "status": status}})
        raise AssertionError(f"unexpected GET {url}")


def make_memu_args() -> SimpleNamespace:
    return SimpleNamespace(
        memu_api_base="http://memu.test",
        memu_api_port=18100,
        memu_poll_interval_sec=0,
        memu_task_timeout_sec=5,
        memu_message_batch_size=100,
    )


def test_memu_adapter_uses_http_endpoints_for_write_retrieve_and_export(tmp_path) -> None:
    recorder = RecordingRequests()
    adapter = MemUAdapter(
        args=make_memu_args(),
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )
    adapter.run_prefix = "bench_a"
    adapter.run_label = "bench_a"

    adapter.check_ready()
    write_result = adapter.write_conversation(
        {
            "conversation_id": "conv-1",
            "source_row_index": 1,
            "train_turns": [
                {"role": "user", "content": "hello", "timestamp_ms": 1000},
                {"role": "assistant", "content": "hi", "timestamp_ms": 2000},
            ],
        }
    )
    snapshot = adapter.capture_write_result(write_result)
    retrieve_result = adapter.retrieve(write_result, {"query": "hello"})
    export_path = adapter.export_raw_storage([write_result], tmp_path)

    assert [call[:2] for call in recorder.calls] == [
        ("GET", "http://memu.test/"),
        ("POST", "http://memu.test/memorize"),
        ("GET", "http://memu.test/memorize/status/memorize-1"),
        ("GET", "http://memu.test/memorize/status/memorize-1"),
        ("POST", "http://memu.test/categories"),
        ("POST", "http://memu.test/retrieve"),
        ("POST", "http://memu.test/categories"),
    ]
    assert write_result["memorize_task"]["task_id"] == "memorize-1"
    assert write_result["memorize_task"]["final_status"] == "COMPLETED"
    assert write_result["runtime_user_id"].startswith("chatjsonl_memu_bench_a_")
    assert snapshot["stored_memory_snapshot"]["categories"][0]["name"] == "relationship_status"
    assert retrieve_result["results"][0]["memory_type"] == "category"
    assert retrieve_result["request_scope"]["user_id"] == write_result["runtime_user_id"]
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    assert payload["cases"][0]["category_snapshot"]["categories"][0]["summary"] == "User discussed a relationship problem."


def test_memu_adapter_source_keeps_http_only_boundary() -> None:
    source = Path("src/framework_adapters/memu_adapter.py").read_text(encoding="utf-8")
    forbidden = ["from memu", "psycopg", "subprocess", "docker", "temporalio"]

    for token in forbidden:
        assert token not in source


def test_memu_adapter_checks_final_status_once_more_before_timeout_error() -> None:
    recorder = TimeoutThenCompleteRequests()
    args = make_memu_args()
    args.memu_task_timeout_sec = 0.1
    adapter = MemUAdapter(
        args=args,
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )
    adapter.run_prefix = "bench_a"

    monotonic_values = itertools.cycle([0.0, 0.05, 0.2, 0.2, 0.2])
    with patch("src.framework_adapters.memu_adapter.time.monotonic", side_effect=lambda: next(monotonic_values)):
        write_result = adapter.write_conversation(
            {
                "conversation_id": "conv-timeout",
                "source_row_index": 3,
                "train_turns": [{"role": "user", "content": "hello", "timestamp_ms": 1000}],
            }
        )

    assert write_result["memorize_task"]["final_status"] == "COMPLETED"
    status_calls = [call for call in recorder.calls if call[1] == "http://memu.test/memorize/status/memorize-1"]
    assert len(status_calls) == 3


def test_memu_adapter_splits_long_conversation_into_multiple_memorize_tasks() -> None:
    recorder = RecordingRequests()
    args = make_memu_args()
    args.memu_message_batch_size = 1
    adapter = MemUAdapter(
        args=args,
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )
    adapter.run_prefix = "bench_a"

    write_result = adapter.write_conversation(
        {
            "conversation_id": "conv-2",
            "source_row_index": 2,
            "train_turns": [
                {"role": "user", "content": "hello", "timestamp_ms": 1000},
                {"role": "assistant", "content": "hi", "timestamp_ms": 2000},
            ],
        }
    )

    memorize_calls = [call for call in recorder.calls if call[1] == "http://memu.test/memorize"]
    assert len(memorize_calls) == 2
    assert len(write_result["write_events"]) == 2
