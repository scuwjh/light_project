from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from src.framework_adapters.zep_adapter import ZepAdapter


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
        self.calls: list[tuple[str, str, dict | None, dict | None, dict | None]] = []

    def get(self, url, params=None, headers=None, timeout=None):  # noqa: ANN001
        self.calls.append(("GET", url, params, None, headers))
        if url.endswith("/api/v2/sessions"):
            return FakeResponse([])
        if "/memory" in url:
            return FakeResponse(
                {
                    "messages": [{"role": "user", "role_type": "user", "content": "hello"}],
                    "relevant_facts": [{"fact": "User likes strawberries.", "uuid": "fact-1"}],
                }
            )
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url, json=None, headers=None, timeout=None):  # noqa: ANN001,A002
        self.calls.append(("POST", url, None, json, headers))
        if url.endswith("/api/v2/sessions"):
            return FakeResponse({"session_id": json["session_id"]}, status_code=201)
        if url.endswith("/memory"):
            return FakeResponse({"message": "OK"}, status_code=201)
        if "/api/v2/sessions/search" in url:
            return FakeResponse(
                {
                    "results": [
                        {
                            "fact": {
                                "fact": "User likes strawberries.",
                                "uuid": "fact-1",
                            }
                        }
                    ]
                }
            )
        raise AssertionError(f"unexpected POST {url}")


def make_zep_args() -> SimpleNamespace:
    return SimpleNamespace(
        zep_api_base="http://zep.test",
        zep_api_port=18002,
        zep_api_secret="zep-test-secret",
        zep_snapshot_timeout_sec=1,
        zep_retrieve_settle_sec=0,
    )


def test_zep_adapter_uses_v2_http_endpoints_with_api_key_auth(tmp_path) -> None:
    recorder = RecordingRequests()
    adapter = ZepAdapter(
        args=make_zep_args(),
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
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "hi"},
            ],
        }
    )
    snapshot = adapter.capture_write_result(write_result)
    retrieve_result = adapter.retrieve(write_result, {"query": "fruit"})
    export_path = adapter.export_raw_storage([write_result], tmp_path)

    assert [call[:2] for call in recorder.calls] == [
        ("GET", "http://zep.test/api/v2/sessions"),
        ("POST", "http://zep.test/api/v2/sessions"),
        ("POST", f"http://zep.test/api/v2/sessions/{write_result['session_id']}/memory"),
        ("GET", f"http://zep.test/api/v2/sessions/{write_result['session_id']}/memory"),
        ("POST", "http://zep.test/api/v2/sessions/search?limit=5"),
        ("GET", f"http://zep.test/api/v2/sessions/{write_result['session_id']}/memory"),
    ]
    auth_headers = [call[4] for call in recorder.calls]
    assert all(headers == {"Authorization": "Api-Key zep-test-secret"} for headers in auth_headers)
    create_session_payload = recorder.calls[1][3]
    assert create_session_payload == {
        "session_id": write_result["session_id"],
        "metadata": {
            "conversation_id": "conv-1",
            "source_row_index": 1,
        },
    }
    add_memory_payload = recorder.calls[2][3]
    assert add_memory_payload["messages"] == [
        {"role": "user", "role_type": "user", "content": "hello"},
        {"role": "assistant", "role_type": "assistant", "content": "hi"},
    ]
    search_payload = recorder.calls[4][3]
    assert search_payload == {
        "text": "fruit",
        "session_ids": [write_result["session_id"]],
    }
    assert write_result["session_id"].startswith("chatjsonl_zep_bench_a_")
    assert snapshot["stored_memory_snapshot_status"] == "fetched"
    assert snapshot["stored_memory_snapshot"]["relevant_facts"][0]["fact"] == "User likes strawberries."
    assert retrieve_result["results"][0]["content"] == "User likes strawberries."
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    assert payload["cases"][0]["memory_snapshot_status"] == "fetched"
    assert payload["cases"][0]["memory_snapshot"]["messages"][0]["content"] == "hello"


def test_zep_adapter_source_keeps_http_only_boundary() -> None:
    source = Path("src/framework_adapters/zep_adapter.py").read_text(encoding="utf-8")
    forbidden = ["from zep", "zep_cloud", "psycopg", "subprocess", "docker"]

    for token in forbidden:
        assert token not in source


def test_zep_adapter_splits_large_writes_into_batches_of_30() -> None:
    recorder = RecordingRequests()
    adapter = ZepAdapter(
        args=make_zep_args(),
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )
    adapter.run_prefix = "bench_b"
    adapter.run_label = "bench_b"

    turns = [{"role": "user", "content": f"msg-{idx}"} for idx in range(31)]
    write_result = adapter.write_conversation(
        {
            "conversation_id": "conv-31",
            "source_row_index": 31,
            "train_turns": turns,
        }
    )

    memory_posts = [call for call in recorder.calls if call[0] == "POST" and call[1].endswith("/memory")]
    assert len(memory_posts) == 2
    assert len(memory_posts[0][3]["messages"]) == 30
    assert len(memory_posts[1][3]["messages"]) == 1
    assert [event["message_count"] for event in write_result["write_events"]] == [30, 1]


def test_zep_adapter_snapshot_is_best_effort_when_memory_temporarily_unavailable() -> None:
    class EventuallyReadyRequests(RecordingRequests):
        def __init__(self) -> None:
            super().__init__()
            self.memory_get_count = 0

        def get(self, url, params=None, headers=None, timeout=None):  # noqa: ANN001
            self.calls.append(("GET", url, params, None, headers))
            if url.endswith("/api/v2/sessions"):
                return FakeResponse([])
            if "/memory" in url:
                self.memory_get_count += 1
                if self.memory_get_count == 1:
                    return FakeResponse({"message": "processing"}, status_code=500)
                return FakeResponse({"messages": [], "relevant_facts": []})
            raise AssertionError(f"unexpected GET {url}")

    adapter = ZepAdapter(
        args=SimpleNamespace(
            zep_api_base="http://zep.test",
            zep_api_port=18002,
            zep_api_secret="zep-test-secret",
            zep_poll_interval_sec=0,
            zep_snapshot_timeout_sec=0,
            zep_retrieve_settle_sec=0,
        ),
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=EventuallyReadyRequests(),
    )

    snapshot = adapter.capture_write_result({"session_id": "session-ready"})

    assert snapshot == {
        "stored_memory_snapshot": None,
        "stored_memory_snapshot_status": "unavailable",
    }


def test_zep_adapter_retrieve_uses_fixed_settle_and_search_only() -> None:
    recorder = RecordingRequests()
    adapter = ZepAdapter(
        args=SimpleNamespace(
            zep_api_base="http://zep.test",
            zep_api_port=18002,
            zep_api_secret="zep-test-secret",
            zep_poll_interval_sec=0,
            zep_snapshot_timeout_sec=0,
            zep_retrieve_settle_sec=0,
        ),
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )

    result = adapter.retrieve({"session_id": "session-ready", "runtime_user_id": "user-ready"}, {"query": "fruit"})

    assert result["results"][0]["content"] == "User likes strawberries."
    assert [call[:2] for call in recorder.calls] == [
        ("POST", "http://zep.test/api/v2/sessions/search?limit=5"),
    ]
