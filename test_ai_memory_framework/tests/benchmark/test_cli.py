from __future__ import annotations

import json
import os

from click.testing import CliRunner

import run_chat_jsonl_benchmark
from run_chat_jsonl_benchmark import build_adapter, cli
from src.shared_env import load_root_env, read_env_file


def test_prepare_command_writes_prepared_cases_file(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    input_path.write_text(
        json.dumps(
            {
                "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
                "conversation": [
                    {"from_user": True, "text": "hello", "ts_ms": 1000, "is_del": False, "is_fold": False},
                    {"from_user": False, "text": "hi", "ts_ms": 1100, "is_del": False, "is_fold": False},
                ],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        ["prepare", str(input_path), "--output-dir", str(tmp_path), "--query-ratio", "0"],
    )

    assert result.exit_code == 0
    assert (tmp_path / "prepared_cases.json").exists()


def test_prepare_command_supports_custom_output_filename(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    input_path.write_text(
        json.dumps(
            {
                "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
                "conversation": [
                    {"from_user": True, "text": "hello", "ts_ms": 1000, "is_del": False, "is_fold": False},
                    {"from_user": False, "text": "hi", "ts_ms": 1100, "is_del": False, "is_fold": False},
                ],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        [
            "prepare",
            str(input_path),
            "--output-dir",
            str(tmp_path),
            "--prepared-name",
            "filp_prepared_cases.json",
        ],
    )

    assert result.exit_code == 0
    assert (tmp_path / "filp_prepared_cases.json").exists()


def test_prepare_command_supports_max_users(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    rows = [
        {
            "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
            "conversation": [
                {"from_user": True, "text": "hello", "ts_ms": 1000, "is_del": False, "is_fold": False},
                {"from_user": False, "text": "hi", "ts_ms": 1100, "is_del": False, "is_fold": False},
            ],
        },
        {
            "info": {"user_id": "u2", "pair_id": "p2", "unique_id": "u2-p2"},
            "conversation": [
                {"from_user": True, "text": "bye", "ts_ms": 1200, "is_del": False, "is_fold": False},
                {"from_user": False, "text": "ok", "ts_ms": 1300, "is_del": False, "is_fold": False},
            ],
        },
    ]
    input_path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")

    result = CliRunner().invoke(
        cli,
        ["prepare", str(input_path), "--output-dir", str(tmp_path), "--max-users", "1"],
    )

    assert result.exit_code == 0
    payload = json.loads((tmp_path / "prepared_cases.json").read_text(encoding="utf-8"))
    assert len(payload["cases"]) == 1
    assert payload["dataset_manifest"]["max_users"] == 1


def test_prepare_command_prints_summary_stats(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    input_path.write_text(
        json.dumps(
            {
                "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
                "conversation": [
                    {"from_user": True, "text": "hello", "ts_ms": 1000, "is_del": False, "is_fold": False},
                    {"from_user": False, "text": "hi", "ts_ms": 1100, "is_del": False, "is_fold": False},
                    {"from_user": True, "text": "question", "ts_ms": 1200, "is_del": False, "is_fold": False},
                    {"from_user": False, "text": "answer", "ts_ms": 1300, "is_del": False, "is_fold": False},
                ],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(cli, ["prepare", str(input_path), "--output-dir", str(tmp_path)])

    assert result.exit_code == 0
    assert "conversation_count =" in result.output
    assert "prepared_cases =" in result.output
    assert "query_turn_count =" in result.output
    assert "train_turn_count =" in result.output
    assert "retrieval_pool_turn_count =" in result.output
    assert "window_10_batch_count =" in result.output


def test_prepare_command_prints_window_10_batch_count(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    messages = []
    for index in range(24):
        messages.append(
            {
                "from_user": index % 2 == 0,
                "text": f"turn-{index}",
                "ts_ms": 1000 + index,
                "is_del": False,
                "is_fold": False,
            }
        )
    input_path.write_text(
        json.dumps(
            {
                "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
                "conversation": messages,
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(cli, ["prepare", str(input_path), "--output-dir", str(tmp_path)])

    assert result.exit_code == 0
    assert "window_10_batch_count = 2" in result.output


def test_write_command_requires_framework_and_emits_progress_summary(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class FakeAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "pair_slice"
        run_label = None

        def check_ready(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            return {"conversation_id": conversation["conversation_id"], "error_count": 0, "runtime_user_id": "u1"}

        def capture_write_result(self, runtime_record):  # noqa: ANN001
            return {"stored_memory_snapshot": [{"memory": f"stored:{runtime_record['conversation_id']}"}]}

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    monkeypatch.setattr("run_chat_jsonl_benchmark.build_adapter", lambda **kwargs: FakeAdapter())

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "isolation_a",
            "--run-label",
            "debug_case",
        ],
    )

    assert result.exit_code == 0
    assert "completed" in result.output.lower()
    payload = json.loads((tmp_path / "write_runs" / "mem0__gpt-4o-mini__pair_slice__debug_case.json").read_text(encoding="utf-8"))
    assert payload["run_prefix"] == "isolation_a"
    assert payload["conversation_results"][0]["stored_memory_snapshot"][0]["memory"] == "stored:conv-1"


def test_write_command_sanitizes_model_name_for_output_filename(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class FakeAdapter:
        framework = "mem0"
        model_name = "Qwen/Qwen2.5-7B-Instruct"
        ingest_mode = "pair_slice"
        run_label = None

        def check_ready(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            return {"conversation_id": conversation["conversation_id"], "error_count": 0, "runtime_user_id": "u1"}

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    monkeypatch.setattr("run_chat_jsonl_benchmark.build_adapter", lambda **kwargs: FakeAdapter())

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "isolation_a",
            "--model-name",
            "Qwen/Qwen2.5-7B-Instruct",
            "--run-label",
            "debug_case",
        ],
    )

    assert result.exit_code == 0
    direct_children = list((tmp_path / "write_runs").glob("*.json"))
    assert len(direct_children) == 1
    assert direct_children[0].name == "mem0__qwen_qwen2_5-7b-instruct__pair_slice__debug_case.json"


def test_write_command_accepts_window_10_ingest_mode(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class FakeAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "window_10"
        run_label = None

        def check_ready(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            return {"conversation_id": conversation["conversation_id"], "error_count": 0, "runtime_user_id": "u1"}

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    monkeypatch.setattr("run_chat_jsonl_benchmark.build_adapter", lambda **kwargs: FakeAdapter())

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "isolation_a",
            "--ingest-mode",
            "window_10",
            "--run-label",
            "debug_case",
        ],
    )

    assert result.exit_code == 0
    assert (tmp_path / "write_runs" / "mem0__gpt-4o-mini__window_10__debug_case.json").exists()


def test_build_adapter_uses_dashscope_env_vars_for_mem0(monkeypatch) -> None:
    for key in [
        "LLM_API_KEY",
        "LLM_BASE_URL",
        "VECTORIZE_API_KEY",
        "VECTORIZE_BASE_URL",
        "MEM0_EMBEDDING_MODEL",
        "DASHSCOPE_API_KEY",
        "DASHSCOPE_EMBEDDING_BASE_URL",
        "DASHSCOPE_EMBEDDING_MODEL",
        "DASHSCOPE_EMBEDDING_DIMS",
    ]:
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("MEMORY_LLM_API_KEY", "gateway-key")
    monkeypatch.setenv("MEMORY_LLM_BASE_URL", "http://192.168.12.226:7000/")
    monkeypatch.setenv("MEMORY_EMBEDDING_API_KEY", "legacy-embedding-key")
    monkeypatch.setenv("MEMORY_EMBEDDING_BASE_URL", "https://api.siliconflow.cn/v1")
    monkeypatch.setenv("MEMORY_EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-8B")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dashscope-key")
    monkeypatch.setenv(
        "DASHSCOPE_EMBEDDING_BASE_URL",
        "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
    )
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v4")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_DIMS", "1024")

    adapter = build_adapter(
        framework="mem0",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
    )

    assert adapter.env_map["LLM_API_KEY"] == "gateway-key"
    assert adapter.env_map["LLM_BASE_URL"] == "http://192.168.12.226:7000/v1"
    assert adapter.env_map["VECTORIZE_API_KEY"] == "dashscope-key"
    assert (
        adapter.env_map["VECTORIZE_BASE_URL"]
        == "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
    )
    assert adapter.args.mem0_embedding_model == "text-embedding-v4"
    assert adapter.args.mem0_embedding_dims == 1024
    assert adapter.args.mem0_collection_name.endswith("__d1024")


def test_build_adapter_allows_mem0_port_override_from_cli(monkeypatch) -> None:
    monkeypatch.delenv("MEM0_API_BASE", raising=False)
    monkeypatch.delenv("MEM0_API_PORT", raising=False)
    monkeypatch.setenv("MEMORY_LLM_API_KEY", "gateway-key")
    monkeypatch.setenv("MEMORY_LLM_BASE_URL", "http://192.168.12.226:7000/")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dashscope-key")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v3")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_BASE_URL", "http://192.168.12.226:7000/v1")

    adapter = build_adapter(
        framework="mem0",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
        adapter_config={"api_port": 18000},
    )

    assert adapter.base_url == "http://localhost:18000"


def test_build_adapter_supports_mem0_prompt_overrides_and_local_vllm(monkeypatch) -> None:
    monkeypatch.delenv("MEM0_API_BASE", raising=False)
    monkeypatch.delenv("MEM0_API_PORT", raising=False)
    monkeypatch.setenv("MEMORY_LLM_API_KEY", "gateway-key")
    monkeypatch.setenv("MEMORY_LLM_BASE_URL", "http://192.168.12.226:7000/")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dashscope-key")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v3")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_BASE_URL", "http://192.168.12.226:7000/v1")

    captured: dict[str, object] = {}

    def fake_resolve(base_url: str, api_key: str = "", timeout_sec: int = 30) -> str:
        captured["base_url"] = base_url
        captured["api_key"] = api_key
        captured["timeout_sec"] = timeout_sec
        return "Qwen3.5-35B-A3B-FP8"

    monkeypatch.setattr(run_chat_jsonl_benchmark, "resolve_openai_model_name", fake_resolve)

    adapter = build_adapter(
        framework="mem0",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
        adapter_config={
            "local_vllm_endpoint": "http://127.0.0.1:8000/v1",
            "fact_prompt": "FACT PROMPT",
            "update_prompt": "UPDATE PROMPT",
        },
    )

    assert captured["base_url"] == "http://127.0.0.1:8000/v1"
    assert adapter.env_map["LLM_BASE_URL"] == "http://127.0.0.1:8000/v1"
    assert adapter.args.mem0_llm_model == "Qwen3.5-35B-A3B-FP8"
    assert adapter.args.mem0_local_vllm_endpoint == "http://127.0.0.1:8000/v1"
    assert adapter.args.mem0_fact_prompt == "FACT PROMPT"
    assert adapter.args.mem0_update_prompt == "UPDATE PROMPT"


def test_build_adapter_keeps_local_vllm_base_when_model_is_pre_resolved(monkeypatch) -> None:
    monkeypatch.setenv("MEMORY_LLM_API_KEY", "gateway-key")
    monkeypatch.setenv("MEMORY_LLM_BASE_URL", "http://192.168.12.226:7000/")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dashscope-key")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v3")
    monkeypatch.setenv("DASHSCOPE_EMBEDDING_BASE_URL", "http://192.168.12.226:7000/v1")

    adapter = build_adapter(
        framework="mem0",
        model_name="ignored-model-name",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
        adapter_config={
            "local_vllm_endpoint": "http://127.0.0.1:8000/v1",
            "llm_model": "Qwen3.5-35B-A3B-FP8",
        },
    )

    assert adapter.env_map["LLM_BASE_URL"] == "http://127.0.0.1:8000/v1"
    assert adapter.args.mem0_llm_model == "Qwen3.5-35B-A3B-FP8"


def test_write_command_passes_mem0_prompt_files_and_local_vllm(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    fact_prompt_file = tmp_path / "fact.txt"
    update_prompt_file = tmp_path / "update.txt"
    fact_prompt_file.write_text("FACT PROMPT", encoding="utf-8")
    update_prompt_file.write_text("UPDATE PROMPT", encoding="utf-8")

    captured: dict[str, object] = {}

    class FakeAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "pair_slice"

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    def fake_build_adapter(**kwargs):  # noqa: ANN003
        captured.update(kwargs)
        return FakeAdapter()

    def fake_resolve(base_url: str, api_key: str = "", timeout_sec: int = 30) -> str:
        captured["resolved_base_url"] = base_url
        captured["resolved_api_key"] = api_key
        captured["resolved_timeout"] = timeout_sec
        return "Qwen3.5-35B-A3B-FP8"

    monkeypatch.setattr(run_chat_jsonl_benchmark, "build_adapter", fake_build_adapter)
    monkeypatch.setattr(run_chat_jsonl_benchmark, "resolve_openai_model_name", fake_resolve)

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "isolation_a",
            "--mem0-fact-prompt-file",
            str(fact_prompt_file),
            "--mem0-update-prompt-file",
            str(update_prompt_file),
            "--local-vllm-endpoint",
            "http://127.0.0.1:8000/v1",
            "--mem0-disable-thinking",
        ],
    )

    assert result.exit_code == 0
    assert captured["resolved_base_url"] == "http://127.0.0.1:8000/v1"
    assert captured["model_name"] == "Qwen3.5-35B-A3B-FP8"
    assert captured["adapter_config"]["fact_prompt"] == "FACT PROMPT"
    assert captured["adapter_config"]["update_prompt"] == "UPDATE PROMPT"
    assert captured["adapter_config"]["fact_prompt_file"] == fact_prompt_file.as_posix()
    assert captured["adapter_config"]["update_prompt_file"] == update_prompt_file.as_posix()
    assert captured["adapter_config"]["local_vllm_endpoint"] == "http://127.0.0.1:8000/v1"
    assert captured["adapter_config"]["llm_model"] == "Qwen3.5-35B-A3B-FP8"
    assert captured["adapter_config"]["enable_thinking"] is False


def test_build_adapter_uses_zep_eventual_consistency_env(monkeypatch) -> None:
    monkeypatch.delenv("ZEP_API_BASE", raising=False)
    monkeypatch.delenv("ZEP_API_PORT", raising=False)
    monkeypatch.setenv("ZEP_API_PORT", "18002")
    monkeypatch.setenv("ZEP_SNAPSHOT_TIMEOUT_SEC", "3")
    monkeypatch.setenv("ZEP_RETRIEVE_SETTLE_SEC", "12")

    adapter = build_adapter(
        framework="zep",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
    )

    assert adapter.base_url == "http://localhost:18002/api/v2"
    assert adapter.snapshot_timeout_sec == 3
    assert adapter.retrieve_settle_sec == 12
    assert adapter.args.zep_api_port == 18002


def test_build_adapter_allows_memu_port_override_from_cli(monkeypatch) -> None:
    monkeypatch.delenv("MEMU_API_BASE", raising=False)
    monkeypatch.delenv("MEMU_API_PORT", raising=False)

    adapter = build_adapter(
        framework="memu",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
        adapter_config={"api_port": 18100},
    )

    assert adapter.base_url == "http://localhost:18100"
    assert adapter.args.memu_api_port == 18100


def test_build_adapter_allows_memos_port_override_from_cli(monkeypatch) -> None:
    monkeypatch.delenv("MEMOS_API_BASE", raising=False)
    monkeypatch.delenv("MEMOS_API_PORT", raising=False)

    adapter = build_adapter(
        framework="memos",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
        adapter_config={"api_port": 18001},
    )

    assert adapter.base_url == "http://localhost:18001"
    assert adapter.args.memos_api_port == 18001
    assert adapter.args.memos_mem_cube_id.startswith("default_cube__isolation_a")


def test_build_adapter_allows_zep_port_override_from_cli(monkeypatch) -> None:
    monkeypatch.delenv("ZEP_API_BASE", raising=False)
    monkeypatch.delenv("ZEP_API_PORT", raising=False)

    adapter = build_adapter(
        framework="zep",
        model_name="gpt-4o-mini",
        ingest_mode="pair_slice",
        run_prefix="isolation_a",
        run_label="debug_case",
        adapter_config={"api_port": 18002},
    )

    assert adapter.base_url == "http://localhost:18002/api/v2"
    assert adapter.args.zep_api_port == 18002


def test_write_command_requires_run_prefix(tmp_path) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
        ],
    )

    assert result.exit_code != 0
    assert "--run-prefix" in result.output


def test_write_command_defaults_run_label_to_run_prefix(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class FakeAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "pair_slice"
        run_label = None

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            return {"conversation_id": conversation["conversation_id"], "error_count": 0, "runtime_user_id": "u1"}

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    monkeypatch.setattr("run_chat_jsonl_benchmark.build_adapter", lambda **kwargs: FakeAdapter())

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "batch_a",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads((tmp_path / "write_runs" / "mem0__gpt-4o-mini__pair_slice__batch_a.json").read_text(encoding="utf-8"))
    assert payload["run_prefix"] == "batch_a"
    assert payload["run_label"] == "batch_a"


def test_write_command_keeps_result_when_snapshot_endpoint_fails(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class FakeAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "pair_slice"
        run_label = None

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            return {"conversation_id": conversation["conversation_id"], "error_count": 0, "runtime_user_id": "u1"}

        def capture_write_result(self, runtime_record):  # noqa: ANN001
            raise RuntimeError(f"snapshot failed: {runtime_record['conversation_id']}")

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    monkeypatch.setattr("run_chat_jsonl_benchmark.build_adapter", lambda **kwargs: FakeAdapter())

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "resume_case",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads((tmp_path / "write_runs" / "mem0__gpt-4o-mini__pair_slice__resume_case.json").read_text(encoding="utf-8"))
    assert payload["conversation_results"][0]["post_error_count"] == 1
    assert "snapshot failed: conv-1" in payload["conversation_results"][0]["post_errors"][0]


def test_write_command_resume_skips_checkpointed_conversations(tmp_path, monkeypatch) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "source_file": "sample.jsonl",
                "generated_at": "2026-03-11T00:00:00+00:00",
                "dataset_manifest": {"source_file": "sample.jsonl"},
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    },
                    {
                        "conversation_id": "conv-2",
                        "source_row_index": 2,
                        "turns": [],
                        "train_turns": [{"role": "user", "content": "hello"}],
                        "retrieval_pool_turns": [],
                        "query_turns": [],
                        "stats": {},
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    checkpoint_dir = tmp_path / "write_runs" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = checkpoint_dir / "mem0__gpt-4o-mini__pair_slice__resume_case.jsonl"
    checkpoint_path.write_text(
        json.dumps({"conversation_id": "conv-1", "runtime_user_id": "u1", "error_count": 0}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    written_ids: list[str] = []

    class FakeAdapter:
        framework = "mem0"
        model_name = "gpt-4o-mini"
        ingest_mode = "pair_slice"
        run_label = None

        def check_ready(self) -> None:
            return None

        def prepare_write(self) -> None:
            return None

        def write_conversation(self, conversation):  # noqa: ANN001
            written_ids.append(conversation["conversation_id"])
            return {
                "conversation_id": conversation["conversation_id"],
                "runtime_user_id": f"u_{conversation['conversation_id']}",
                "error_count": 0,
            }

        def export_raw_storage(self, runtime_records, output_dir):  # noqa: ANN001
            path = output_dir / "raw.json"
            path.write_text("[]", encoding="utf-8")
            return path

    monkeypatch.setattr("run_chat_jsonl_benchmark.build_adapter", lambda **kwargs: FakeAdapter())

    result = CliRunner().invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--run-prefix",
            "resume_case",
            "--resume",
        ],
    )

    assert result.exit_code == 0
    assert written_ids == ["conv-2"]
    payload = json.loads((tmp_path / "write_runs" / "mem0__gpt-4o-mini__pair_slice__resume_case.json").read_text(encoding="utf-8"))
    assert [item["conversation_id"] for item in payload["conversation_results"]] == ["conv-1", "conv-2"]
    assert payload["resumed"] is True
    assert payload["resumed_count"] == 1


def test_load_root_env_reads_missing_values_from_root_dot_env(tmp_path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'MEMORY_LLM_API_KEY="shared-key"\nMEMORY_LLM_BASE_URL="http://example.com/v1"\n',
        encoding="utf-8",
    )
    monkeypatch.delenv("MEMORY_LLM_API_KEY", raising=False)
    monkeypatch.setenv("MEMORY_LLM_BASE_URL", "http://already-set/v1")

    loaded = load_root_env(env_file)

    assert loaded["MEMORY_LLM_API_KEY"] == "shared-key"
    assert "MEMORY_LLM_API_KEY" in loaded
    assert "MEMORY_LLM_BASE_URL" not in loaded
    assert os.environ["MEMORY_LLM_API_KEY"] == "shared-key"
    assert os.environ["MEMORY_LLM_BASE_URL"] == "http://already-set/v1"


def test_read_env_file_returns_root_env_mapping(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'MEMORY_LLM_API_KEY="shared-key"\nMEMORY_EMBEDDING_MODEL="Qwen/Qwen3-Embedding-8B"\n',
        encoding="utf-8",
    )

    env_map = read_env_file(env_file)

    assert env_map == {
        "MEMORY_LLM_API_KEY": "shared-key",
        "MEMORY_EMBEDDING_MODEL": "Qwen/Qwen3-Embedding-8B",
    }
