from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from src.framework_adapters.memos_adapter import MemOSAdapter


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
        self.add_payloads: list[dict] = []

    def get(self, url, params=None, timeout=None):  # noqa: ANN001
        self.calls.append(("GET", url, params, None))
        if url.endswith("/openapi.json"):
            return FakeResponse({"openapi": "3.1.0"})
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url, json=None, timeout=None):  # noqa: ANN001,A002
        self.calls.append(("POST", url, None, json))
        if url.endswith("/product/add"):
            self.add_payloads.append(json)
            return FakeResponse({"code": 200, "message": "Memory created successfully"})
        if "/product/scheduler/wait" in url:
            return FakeResponse({"code": 200, "message": "idle"})
        if url.endswith("/product/search"):
            return FakeResponse(
                {
                    "code": 200,
                    "data": {
                        "memory_list": [
                            {
                                "memory": "User likes strawberries.",
                                "score": 0.93,
                                "id": "mem-1",
                                "metadata": {"category": "preference"},
                            }
                        ]
                    },
                }
            )
        if url.endswith("/product/get_all"):
            return FakeResponse(
                {
                    "code": 200,
                    "data": {
                        "memory_list": [
                            {
                                "memory": "User likes strawberries.",
                                "memory_type": "text_mem",
                            }
                        ]
                    },
                }
            )
        raise AssertionError(f"unexpected POST {url}")


class ProductSearchShapeRequests(RecordingRequests):
    def post(self, url, json=None, timeout=None):  # noqa: ANN001,A002
        self.calls.append(("POST", url, None, json))
        if url.endswith("/product/search"):
            return FakeResponse(
                {
                    "code": 200,
                    "message": "Search completed successfully",
                    "data": {
                        "text_mem": [
                            {
                                "cube_id": "default_cube__bench_a",
                                "memories": [
                                    {
                                        "id": "mem-2",
                                        "memory": "Banita expected things to improve around September.",
                                        "metadata": {
                                            "memory_type": "WorkingMemory",
                                            "relativity": 0.46,
                                        },
                                        "ref_id": "[mem-2]",
                                    }
                                ],
                            }
                        ]
                    },
                }
            )
        return super().post(url, json=json, timeout=timeout)


def make_memos_args() -> SimpleNamespace:
    return SimpleNamespace(
        memos_api_base="http://memos.test",
        memos_api_port=18001,
        memos_mem_cube_id="default_cube__bench_a",
        memos_search_mode="fast",
        memos_add_mode="async",
        memos_add_timeout_sec=30,
        memos_wait_timeout_sec=60,
        memos_poll_interval_sec=0.1,
        memos_message_batch_size=100,
    )


def test_memos_adapter_uses_http_endpoints_for_write_retrieve_and_export(tmp_path) -> None:
    recorder = RecordingRequests()
    adapter = MemOSAdapter(
        args=make_memos_args(),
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
    retrieve_result = adapter.retrieve(write_result, {"query": "fruit"})
    export_path = adapter.export_raw_storage([write_result], tmp_path)

    call_pairs = [call[:2] for call in recorder.calls]
    assert call_pairs[0] == ("GET", "http://memos.test/openapi.json")
    assert call_pairs[1] == ("POST", "http://memos.test/product/add")
    assert call_pairs[2][0] == "POST"
    assert call_pairs[2][1].startswith("http://memos.test/product/scheduler/wait?")
    assert call_pairs[3:] == [
        ("POST", "http://memos.test/product/get_all"),
        ("POST", "http://memos.test/product/search"),
        ("POST", "http://memos.test/product/get_all"),
    ]
    assert recorder.add_payloads[0]["async_mode"] == "async"
    assert write_result["runtime_user_id"].startswith("chatjsonl_memos_bench_a_")
    assert write_result["runtime_session_id"].startswith("session_bench_a_")
    assert snapshot["stored_memory_snapshot"]["memory_list"][0]["memory"] == "User likes strawberries."
    assert retrieve_result["results"][0]["content"] == "User likes strawberries."
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    assert payload["cases"][0]["memory_snapshot"]["memory_list"][0]["memory_type"] == "text_mem"


def test_memos_adapter_source_keeps_http_only_boundary() -> None:
    source = Path("src/framework_adapters/memos_adapter.py").read_text(encoding="utf-8")
    forbidden = ["from memos import", "psycopg", "subprocess", "docker", "qdrant_client"]

    for token in forbidden:
        assert token not in source


def test_memos_adapter_parses_product_search_text_mem_shape() -> None:
    recorder = ProductSearchShapeRequests()
    adapter = MemOSAdapter(
        args=make_memos_args(),
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )
    runtime_record = {
        "runtime_user_id": "user-1",
        "runtime_session_id": "session-1",
        "mem_cube_id": "default_cube__bench_a",
    }

    result = adapter.retrieve(runtime_record, {"query": "when things improve", "limit": 5})

    assert len(result["results"]) == 1
    assert result["results"][0]["content"] == "Banita expected things to improve around September."
    assert result["results"][0]["memory_type"] == "WorkingMemory"
    assert result["results"][0]["score"] == 0.46


def test_memos_adapter_splits_messages_into_multiple_async_batches() -> None:
    recorder = RecordingRequests()
    args = make_memos_args()
    args.memos_message_batch_size = 1
    adapter = MemOSAdapter(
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

    assert len(recorder.add_payloads) == 2
    assert all(payload["async_mode"] == "async" for payload in recorder.add_payloads)
    assert len(write_result["write_events"]) == 2
