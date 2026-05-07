from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from src.framework_adapters.base import BaseBenchmarkAdapter
from src.framework_adapters.mem0_adapter import Mem0Adapter


class DummyAdapter(BaseBenchmarkAdapter):
    def check_ready(self) -> None:
        return None

    def write_conversation(self, conversation):  # type: ignore[override]
        return {"conversation_id": conversation["conversation_id"], "error_count": 0}

    def retrieve(self, runtime_record, request_payload):  # type: ignore[override]
        return {"runtime_record": runtime_record, "request_payload": request_payload}

    def export_raw_storage(self, runtime_records, output_dir: Path):  # type: ignore[override]
        return output_dir / "raw.json"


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
            return FakeResponse({"status": "ok"})
        if url.endswith("/memories"):
            return FakeResponse({"results": [{"memory": "stored"}]})
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url, json=None, timeout=None):  # noqa: ANN001,A002
        self.calls.append(("POST", url, None, json))
        if url.endswith("/configure"):
            return FakeResponse({"message": "configured"})
        if url.endswith("/memories"):
            return FakeResponse({"results": [{"id": "m1"}]})
        if url.endswith("/search"):
            return FakeResponse({"results": [{"memory": "match", "score": 0.8}]})
        raise AssertionError(f"unexpected POST {url}")


def make_mem0_args() -> SimpleNamespace:
    return SimpleNamespace(
        mem0_api_base="http://mem0.test",
        mem0_api_port=18000,
        mem0_pg_host="localhost",
        mem0_pg_port=8432,
        mem0_pg_dbname="postgres",
        mem0_pg_user="postgres",
        mem0_pg_password="postgres",
        mem0_collection_name="memories",
        mem0_embedding_model="Qwen/Qwen3-Embedding-8B",
        mem0_embedding_timeout_sec=30,
        mem0_reranker_model="gpt-4o-mini",
        mem0_reranker_top_k=5,
        mem0_reranker_max_tokens=60,
        mem0_llm_model="gpt-4o-mini",
        mem0_enable_thinking=None,
        mem0_local_vllm_endpoint=None,
        mem0_fact_prompt=None,
        mem0_update_prompt=None,
    )


def test_benchmark_adapter_contract_exposes_ready_write_retrieve_and_export(tmp_path) -> None:
    adapter = DummyAdapter(framework="mem0", model_name="gpt-4o-mini", ingest_mode="user_only")

    adapter.check_ready()
    result = adapter.write_conversation({"conversation_id": "conv-1"})

    assert adapter.experiment_unit == "mem0__gpt-4o-mini__user_only"
    assert result["conversation_id"] == "conv-1"
    assert adapter.retrieve({"runtime_user_id": "u1"}, {"query": "hello"})["request_payload"]["query"] == "hello"
    assert adapter.export_raw_storage([result], tmp_path) == tmp_path / "raw.json"


def test_mem0_adapter_uses_http_endpoints_for_write_search_and_export(tmp_path) -> None:
    recorder = RecordingRequests()
    adapter = Mem0Adapter(
        args=make_mem0_args(),
        env_map={
            "LLM_API_KEY": "llm-key",
            "LLM_BASE_URL": "http://llm.example/v1",
            "VECTORIZE_API_KEY": "embed-key",
            "VECTORIZE_BASE_URL": "http://embed.example/v1",
        },
        model_name="gpt-4o-mini",
        ingest_mode="user_only",
        requests_module=recorder,
    )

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
    retrieve_result = adapter.retrieve(write_result, {"query": "hello"})
    export_path = adapter.export_raw_storage([write_result], tmp_path)

    assert [call[:2] for call in recorder.calls] == [
        ("GET", "http://mem0.test/health"),
        ("POST", "http://mem0.test/configure"),
        ("POST", "http://mem0.test/memories"),
        ("POST", "http://mem0.test/search"),
        ("GET", "http://mem0.test/memories"),
    ]
    assert retrieve_result["results"][0]["memory"] == "match"
    assert write_result["write_events"][0]["messages"][0]["content"] == "hello"
    assert write_result["write_events"][0]["response"]["results"][0]["id"] == "m1"
    payload = json.loads(export_path.read_text(encoding="utf-8"))
    assert payload["cases"][0]["rows"][0]["memory"] == "stored"


def test_mem0_adapter_can_capture_stored_memory_snapshot() -> None:
    recorder = RecordingRequests()
    adapter = Mem0Adapter(
        args=make_mem0_args(),
        env_map={
            "LLM_API_KEY": "llm-key",
            "LLM_BASE_URL": "http://llm.example/v1",
            "VECTORIZE_API_KEY": "embed-key",
            "VECTORIZE_BASE_URL": "http://embed.example/v1",
        },
        model_name="gpt-4o-mini",
        ingest_mode="user_only",
        requests_module=recorder,
    )

    snapshot = adapter.capture_write_result({"runtime_user_id": "u1"})

    assert snapshot["stored_memory_snapshot"][0]["memory"] == "stored"


def test_mem0_adapter_capture_write_result_soft_fails_on_http_error() -> None:
    class SnapshotFailingRequests(RecordingRequests):
        def get(self, url, params=None, timeout=None):  # noqa: ANN001
            self.calls.append(("GET", url, params, None))
            if url.endswith("/health"):
                return FakeResponse({"status": "ok"})
            if url.endswith("/memories"):
                return FakeResponse({"detail": "boom"}, status_code=500)
            raise AssertionError(f"unexpected GET {url}")

    adapter = Mem0Adapter(
        args=make_mem0_args(),
        env_map={
            "LLM_API_KEY": "llm-key",
            "LLM_BASE_URL": "http://llm.example/v1",
            "VECTORIZE_API_KEY": "embed-key",
            "VECTORIZE_BASE_URL": "http://embed.example/v1",
        },
        model_name="gpt-4o-mini",
        ingest_mode="user_only",
        requests_module=SnapshotFailingRequests(),
    )

    snapshot = adapter.capture_write_result({"runtime_user_id": "u1"})

    assert snapshot["post_error_count"] == 1
    assert snapshot["stored_memory_snapshot"] == []
    assert "http 500" in snapshot["post_errors"][0]


def test_mem0_adapter_build_config_uses_dashscope_embedder() -> None:
    adapter = Mem0Adapter(
        args=make_mem0_args(),
        env_map={
            "LLM_API_KEY": "llm-key",
            "LLM_BASE_URL": "http://llm.example/v1",
            "VECTORIZE_API_KEY": "dashscope-key",
            "VECTORIZE_BASE_URL": "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
        },
        model_name="gpt-4o-mini",
        ingest_mode="user_only",
    )

    config = adapter.build_config()

    assert config["embedder"]["provider"] == "dashscope"
    assert config["embedder"]["config"]["api_key"] == "dashscope-key"
    assert (
        config["embedder"]["config"]["base_url"]
        == "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
    )
    assert config["vector_store"]["config"]["embedding_model_dims"] == 1024


def test_mem0_adapter_build_config_supports_custom_prompts_and_llm_override() -> None:
    args = make_mem0_args()
    args.mem0_llm_model = "Qwen3.5-35B-A3B-FP8"
    args.mem0_fact_prompt = "FACT PROMPT"
    args.mem0_update_prompt = "UPDATE PROMPT"
    args.mem0_enable_thinking = False
    adapter = Mem0Adapter(
        args=args,
        env_map={
            "LLM_API_KEY": "llm-key",
            "LLM_BASE_URL": "http://127.0.0.1:8000/v1",
            "VECTORIZE_API_KEY": "dashscope-key",
            "VECTORIZE_BASE_URL": "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
        },
        model_name="gpt-4o-mini",
        ingest_mode="user_only",
    )

    config = adapter.build_config()

    assert config["llm"]["config"]["model"] == "Qwen3.5-35B-A3B-FP8"
    assert config["llm"]["config"]["openai_base_url"] == "http://127.0.0.1:8000/v1"
    assert config["llm"]["config"]["temperature"] == 1.0
    assert config["llm"]["config"]["max_tokens"] == 8192
    assert config["llm"]["config"]["top_p"] == 0.95
    assert config["llm"]["config"]["presence_penalty"] == 1.5
    assert config["llm"]["config"]["enable_thinking"] is False
    assert "top_k" not in config["llm"]["config"]
    assert "min_p" not in config["llm"]["config"]
    assert "repetition_penalty" not in config["llm"]["config"]
    assert config["custom_fact_extraction_prompt"] == "FACT PROMPT"
    assert config["custom_update_memory_prompt"] == "UPDATE PROMPT"


def test_mem0_adapter_window_10_batches_messages_in_non_overlapping_chunks() -> None:
    recorder = RecordingRequests()
    adapter = Mem0Adapter(
        args=make_mem0_args(),
        env_map={
            "LLM_API_KEY": "llm-key",
            "LLM_BASE_URL": "http://llm.example/v1",
            "VECTORIZE_API_KEY": "embed-key",
            "VECTORIZE_BASE_URL": "http://embed.example/v1",
        },
        model_name="gpt-4o-mini",
        ingest_mode="window_10",
        requests_module=recorder,
    )

    turns = []
    for index in range(23):
        turns.append(
            {
                "role": "user" if index % 2 == 0 else "assistant",
                "content": f"turn-{index}",
            }
        )

    write_result = adapter.write_conversation(
        {
            "conversation_id": "conv-window-10",
            "source_row_index": 1,
            "train_turns": turns,
        }
    )

    memory_calls = [call for call in recorder.calls if call[1] == "http://mem0.test/memories"]
    assert len(memory_calls) == 3
    assert len(memory_calls[0][3]["messages"]) == 10
    assert len(memory_calls[1][3]["messages"]) == 10
    assert len(memory_calls[2][3]["messages"]) == 3
    assert memory_calls[0][3]["messages"][0]["content"] == "turn-0"
    assert memory_calls[1][3]["messages"][0]["content"] == "turn-10"
    assert memory_calls[2][3]["messages"][0]["content"] == "turn-20"
    assert write_result["input_count"] == 3


def test_adapter_sources_do_not_keep_sdk_db_or_process_control_coupling() -> None:
    mem0_source = Path("src/framework_adapters/mem0_adapter.py").read_text(encoding="utf-8")
    ever_source = Path("src/framework_adapters/evermemos_adapter.py").read_text(encoding="utf-8")
    forbidden = ["psycopg2", "Memory.from_config", "from mem0 import", "subprocess", "lsof", "SIGKILL", "SIGTERM"]

    for token in forbidden:
        assert token not in mem0_source
        assert token not in ever_source
