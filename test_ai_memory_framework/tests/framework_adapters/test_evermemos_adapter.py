from __future__ import annotations

import json
from types import SimpleNamespace

from src.framework_adapters.evermemos_adapter import EverMemOSAdapter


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

    def get(self, url, params=None, timeout=None):  # noqa: ANN001
        self.calls.append(("GET", url, params, None))
        if url.endswith("/health"):
            return FakeResponse({"status": "healthy"})
        if url.endswith("/api/v1/memories/search"):
            return FakeResponse({"result": {"memories": [{"content": "match", "score": 0.7}]}})
        if url.endswith("/api/v1/memories"):
            return FakeResponse({"result": {"memories": [{"content": "stored"}]}})
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url, json=None, params=None, timeout=None):  # noqa: ANN001,A002
        self.calls.append(("POST", url, params, json))
        if url.endswith("/api/v1/memories/conversation-meta"):
            return FakeResponse({"result": {"group_id": json["group_id"]}})
        if url.endswith("/api/v1/memories"):
            return FakeResponse({"result": {"count": 1}})
        raise AssertionError(f"unexpected POST {url}")


def make_ever_args() -> SimpleNamespace:
    return SimpleNamespace(
        ever_api_base="http://ever.test",
        ever_post_sleep_sec=0,
        ever_wait_episodic_timeout_sec=0,
        ever_scene="assistant",
    )


def test_evermemos_adapter_uses_http_endpoints_without_process_lifecycle(tmp_path) -> None:
    recorder = RecordingRequests()
    adapter = EverMemOSAdapter(
        args=make_ever_args(),
        model_name="gpt-5-mini",
        ingest_mode="pair_slice",
        requests_module=recorder,
    )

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
    retrieve_result = adapter.retrieve(write_result, {"query": "hello"})
    export_path = adapter.export_raw_storage([write_result], tmp_path)

    assert not hasattr(adapter, "start_if_needed")
    assert not hasattr(adapter, "stop")
    assert [call[:2] for call in recorder.calls] == [
        ("GET", "http://ever.test/health"),
        ("POST", "http://ever.test/api/v1/memories/conversation-meta"),
        ("POST", "http://ever.test/api/v1/memories"),
        ("POST", "http://ever.test/api/v1/memories"),
        ("GET", "http://ever.test/api/v1/memories/search"),
        ("GET", "http://ever.test/api/v1/memories"),
    ]
    assert retrieve_result["result"]["memories"][0]["content"] == "match"
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    assert payload["cases"][0]["raw_response"]["result"]["memories"][0]["content"] == "stored"


def test_evermemos_adapter_requires_explicit_scene() -> None:
    args = make_ever_args()
    args.ever_scene = "assistant"

    adapter = EverMemOSAdapter(args=args, model_name="gpt-5-mini", ingest_mode="pair_slice")

    assert adapter.scene == "assistant"
