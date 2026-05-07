from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

import run_fact_prompt_lab
from run_fact_prompt_lab import cli


def test_prepare_cases_command_writes_fact_cases_file(tmp_path: Path) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "train_turns": [
                            {"role": "user", "content": "I live in Shanghai", "turn_index": 0},
                            {"role": "assistant", "content": "Nice city", "turn_index": 1},
                        ],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        [
            "prepare-cases",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--prepared-name",
            "fact_cases.json",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads((tmp_path / "fact_cases.json").read_text(encoding="utf-8"))
    assert payload["fact_cases"][0]["case_id"] == "conv-1__chunk_001"
    assert "fact_case_count = 1" in result.output


def test_prepare_cases_command_supports_max_size(tmp_path: Path) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "train_turns": [
                            {"role": "user", "content": "u1", "turn_index": 0},
                            {"role": "assistant", "content": "a1", "turn_index": 1},
                            {"role": "user", "content": "u2", "turn_index": 2},
                            {"role": "assistant", "content": "a2", "turn_index": 3},
                        ],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        [
            "prepare-cases",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--prepared-name",
            "fact_cases.json",
            "--max-size",
            "1",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads((tmp_path / "fact_cases.json").read_text(encoding="utf-8"))
    assert len(payload["fact_cases"]) == 1


def test_prepare_cases_command_shuffle_seed_applies_before_max_size(tmp_path: Path) -> None:
    prepared_file = tmp_path / "prepared_cases.json"
    prepared_file.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "conversation_id": f"conv-{index}",
                        "source_row_index": index,
                        "train_turns": [
                            {"role": "user", "content": f"u{index}", "turn_index": 0},
                            {"role": "assistant", "content": f"a{index}", "turn_index": 1},
                        ],
                    }
                    for index in range(5)
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        [
            "prepare-cases",
            "--prepared-file",
            str(prepared_file),
            "--output-dir",
            str(tmp_path),
            "--prepared-name",
            "fact_cases.json",
            "--max-size",
            "2",
            "--shuffle-seed",
            "7",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads((tmp_path / "fact_cases.json").read_text(encoding="utf-8"))
    assert [row["conversation_id"] for row in payload["fact_cases"]] == ["conv-2", "conv-4"]


def test_run_command_supports_debug_smoke_mode(tmp_path: Path) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps(
            {
                "fact_cases": [
                    {
                        "case_id": "conv-1__chunk_001",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 1,
                        "messages": [
                            {"role": "user", "content": "I like jazz"},
                            {"role": "assistant", "content": "noted"},
                        ],
                        "input_text": "user: I like jazz\nassistant: noted\n",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Return JSON", encoding="utf-8")

    result = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_file),
            "--output-dir",
            str(tmp_path),
            "--debug",
        ],
    )

    assert result.exit_code == 0
    assert "written_count = 1" in result.output
    summary_files = list((tmp_path / "runs").glob("*.json"))
    result_files = list((tmp_path / "results").glob("*.jsonl"))
    assert len(summary_files) == 1
    assert len(result_files) == 1


def test_run_command_supports_max_size(tmp_path: Path) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps(
            {
                "fact_cases": [
                    {
                        "case_id": "conv-1__chunk_001",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 1,
                        "messages": [{"role": "user", "content": "I like jazz"}],
                        "input_text": "user: I like jazz\n",
                    },
                    {
                        "case_id": "conv-1__chunk_002",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 2,
                        "messages": [{"role": "user", "content": "I live in Shanghai"}],
                        "input_text": "user: I live in Shanghai\n",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Prompt A", encoding="utf-8")

    result = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_file),
            "--model-name",
            "gpt-4o-mini",
            "--output-dir",
            str(tmp_path),
            "--max-size",
            "1",
            "--debug",
        ],
    )

    assert result.exit_code == 0
    result_files = list((tmp_path / "results").glob("*.jsonl"))
    assert len(result_files) == 1
    assert len(result_files[0].read_text(encoding="utf-8").splitlines()) == 1


def test_run_command_shuffle_seed_applies_before_max_size(tmp_path: Path) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps(
            {
                "fact_cases": [
                    {
                        "case_id": f"conv-{index}__chunk_001",
                        "conversation_id": f"conv-{index}",
                        "source_row_index": index,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 1,
                        "messages": [{"role": "user", "content": f"msg-{index}"}],
                        "input_text": f"user: msg-{index}\n",
                    }
                    for index in range(5)
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Prompt A", encoding="utf-8")

    result = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_file),
            "--model-name",
            "gpt-4o-mini",
            "--output-dir",
            str(tmp_path),
            "--max-size",
            "2",
            "--shuffle-seed",
            "7",
            "--debug",
        ],
    )

    assert result.exit_code == 0
    result_files = list((tmp_path / "results").glob("*.jsonl"))
    assert len(result_files) == 1
    rows = [json.loads(line) for line in result_files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
    selected_case_ids = [row["case_id"] for row in rows]
    assert selected_case_ids == ["conv-4__chunk_001", "conv-0__chunk_001"]


def test_run_command_cross_runs_multiple_prompt_files_and_models(tmp_path: Path) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps(
            {
                "fact_cases": [
                    {
                        "case_id": "conv-1__chunk_001",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 1,
                        "messages": [{"role": "user", "content": "I like jazz"}],
                        "input_text": "user: I like jazz\n",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prompt_a = tmp_path / "prompt_a.txt"
    prompt_b = tmp_path / "prompt_b.txt"
    prompt_a.write_text("Prompt A", encoding="utf-8")
    prompt_b.write_text("Prompt B", encoding="utf-8")

    result = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_a),
            "--prompt-file",
            str(prompt_b),
            "--model-name",
            "gpt-4o-mini",
            "--model-name",
            "gpt-5-mini",
            "--output-dir",
            str(tmp_path),
            "--task-workers",
            "2",
            "--max-workers",
            "3",
            "--debug",
        ],
    )

    assert result.exit_code == 0
    assert len(list((tmp_path / "runs").glob("*.json"))) == 4
    assert len(list((tmp_path / "results").glob("*.jsonl"))) == 4


def test_run_command_resumes_without_duplicate_rows(tmp_path: Path) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps(
            {
                "fact_cases": [
                    {
                        "case_id": "conv-1__chunk_001",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 1,
                        "messages": [{"role": "user", "content": "I like jazz"}],
                        "input_text": "user: I like jazz\n",
                    },
                    {
                        "case_id": "conv-1__chunk_002",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 2,
                        "messages": [{"role": "user", "content": "I live in Shanghai"}],
                        "input_text": "user: I live in Shanghai\n",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Prompt A", encoding="utf-8")

    first = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_file),
            "--model-name",
            "gpt-4o-mini",
            "--output-dir",
            str(tmp_path),
            "--debug",
        ],
    )
    second = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_file),
            "--model-name",
            "gpt-4o-mini",
            "--output-dir",
            str(tmp_path),
            "--debug",
        ],
    )

    assert first.exit_code == 0
    assert second.exit_code == 0
    result_files = list((tmp_path / "results").glob("*.jsonl"))
    assert len(result_files) == 1
    assert len(result_files[0].read_text(encoding="utf-8").splitlines()) == 2
    assert "skipped_count = 2" in second.output


def test_run_command_supports_local_vllm_endpoint(tmp_path: Path, monkeypatch) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps(
            {
                "fact_cases": [
                    {
                        "case_id": "conv-1__chunk_001",
                        "conversation_id": "conv-1",
                        "source_row_index": 1,
                        "ingest_mode": "pair_slice",
                        "chunk_index": 1,
                        "messages": [{"role": "user", "content": "I like jazz"}],
                        "input_text": "user: I like jazz\n",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Prompt A", encoding="utf-8")

    captured: dict[str, object] = {}

    def fake_resolve(base_url: str, api_key: str = "", timeout_sec: int = 30) -> str:
        captured["resolved_base_url"] = base_url
        captured["resolved_api_key"] = api_key
        captured["resolved_timeout"] = timeout_sec
        return "Qwen3.5-35B-A3B-FP8"

    def fake_run_openai_fact_cases(**kwargs):  # noqa: ANN003
        captured["kwargs"] = kwargs
        summary_file = tmp_path / "runs" / "fake.json"
        summary_file.parent.mkdir(parents=True, exist_ok=True)
        summary_file.write_text("{}", encoding="utf-8")
        return {
            "summary_file": summary_file.as_posix(),
            "total_case_count": 1,
            "scheduled_count": 1,
            "written_count": 1,
            "skipped_count": 0,
            "error_count": 0,
        }

    monkeypatch.setattr(run_fact_prompt_lab, "resolve_openai_model_name", fake_resolve)
    monkeypatch.setattr(run_fact_prompt_lab, "run_openai_fact_cases", fake_run_openai_fact_cases)

    result = CliRunner().invoke(
        cli,
        [
            "run",
            "--fact-cases-file",
            str(fact_cases_file),
            "--prompt-file",
            str(prompt_file),
            "--model-name",
            "ignored-model-name",
            "--local-vllm-endpoint",
            "http://127.0.0.1:8000/v1",
            "--output-dir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert captured["resolved_base_url"] == "http://127.0.0.1:8000/v1"
    assert captured["kwargs"]["model_name"] == "Qwen3.5-35B-A3B-FP8"
    assert captured["kwargs"]["openai_base_url"] == "http://127.0.0.1:8000/v1"
