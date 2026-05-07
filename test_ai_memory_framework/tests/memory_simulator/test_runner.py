from __future__ import annotations

import json
from pathlib import Path

import backoff

from src.fact_prompt_lab.schema import PromptSpec
from src.memory_simulator.runner import SimulationRunIdentity, run_simulation_case, run_simulation_cases_with_response_fns
from src.memory_simulator.schema import SimulationCase


def test_run_simulation_case_embeds_single_text_and_reuses_cache(tmp_path: Path) -> None:
    fact_count = 11
    facts = [f"fact-{index}" for index in range(fact_count)]
    embedding_calls: list[list[str]] = []

    def fact_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        return {"content": json.dumps({"facts": facts}, ensure_ascii=False)}

    def update_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        return {
            "content": json.dumps(
                {
                    "memory": [{"text": fact, "event": "ADD"} for fact in facts],
                },
                ensure_ascii=False,
            )
        }

    def embedding_fn(texts: list[str]) -> list[list[float]]:
        embedding_calls.append(list(texts))
        if len(texts) != 1:
            raise RuntimeError(f"embedding 请求必须逐条发送，当前 batch={len(texts)}")
        return [[float(len(texts[0]))]]

    simulation_case = SimulationCase.model_validate(
        {
            "case_id": "case-1",
            "conversation_id": "conv-1",
            "source_row_index": 1,
            "ingest_mode": "window_10",
            "rounds": [
                {
                    "round_index": 1,
                    "messages": [{"role": "user", "content": "hello"}],
                    "input_text": "hello",
                }
            ],
        }
    )
    run_identity = SimulationRunIdentity(
        run_key="run-key",
        run_token="run-token",
        input_fingerprint="prepared-md5",
        fact_prompt_md5="fact-md5",
        update_prompt_md5="update-md5",
        request_config_token="req-token",
        results_file=tmp_path / "results.jsonl",
        summary_file=tmp_path / "summary.json",
        errors_file=tmp_path / "errors.jsonl",
    )
    prompt_spec = PromptSpec(prompt_name="prompt", prompt_file=None, prompt_text="Return JSON")

    results = run_simulation_case(
        simulation_case,
        run_identity=run_identity,
        fact_prompt_spec=prompt_spec,
        update_prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        fact_response_fn=fact_response_fn,
        update_response_fn=update_response_fn,
        embedding_fn=embedding_fn,
    )

    assert len(results) == 1
    assert results[0].error is None
    assert len(embedding_calls) == fact_count
    assert all(len(call) == 1 for call in embedding_calls)


def test_run_simulation_cases_with_response_fns_reruns_failed_case_and_cleans_stale_rows(tmp_path: Path) -> None:
    input_file = tmp_path / "input.json"
    input_file.write_text('{"cases": []}', encoding="utf-8")
    fact_prompt_file = tmp_path / "fact.txt"
    fact_prompt_file.write_text("Return JSON", encoding="utf-8")
    update_prompt_file = tmp_path / "update.txt"
    update_prompt_file.write_text("Return JSON", encoding="utf-8")
    prompt_spec = PromptSpec(prompt_name="prompt", prompt_file=str(fact_prompt_file), prompt_text="Return JSON")
    simulation_case = SimulationCase.model_validate(
        {
            "case_id": "case-1",
            "conversation_id": "conv-1",
            "source_row_index": 1,
            "ingest_mode": "window_10",
            "rounds": [
                {"round_index": 1, "messages": [{"role": "user", "content": "r1"}], "input_text": "r1"},
                {"round_index": 2, "messages": [{"role": "user", "content": "r2"}], "input_text": "r2"},
            ],
        }
    )

    def fact_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        return {"content": json.dumps({"facts": ["same fact"]}, ensure_ascii=False)}

    update_calls = {"count": 0}

    def failing_update_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        update_calls["count"] += 1
        if update_calls["count"] == 2:
            raise RuntimeError("503 Service Unavailable")
        return {"content": json.dumps({"memory": [{"text": "same fact", "event": "ADD"}]}, ensure_ascii=False)}

    def success_update_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        return {"content": json.dumps({"memory": [{"text": "same fact", "event": "ADD"}]}, ensure_ascii=False)}

    def embedding_fn(texts: list[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]

    first = run_simulation_cases_with_response_fns(
        simulation_cases=[simulation_case],
        input_file=input_file,
        input_fingerprint="input-fp",
        fact_prompt_file=fact_prompt_file,
        fact_prompt_spec=prompt_spec,
        update_prompt_file=update_prompt_file,
        update_prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        output_dir=tmp_path,
        fact_response_fn=fact_response_fn,
        update_response_fn=failing_update_response_fn,
        embedding_fn=embedding_fn,
        max_workers=1,
    )
    second = run_simulation_cases_with_response_fns(
        simulation_cases=[simulation_case],
        input_file=input_file,
        input_fingerprint="input-fp",
        fact_prompt_file=fact_prompt_file,
        fact_prompt_spec=prompt_spec,
        update_prompt_file=update_prompt_file,
        update_prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        output_dir=tmp_path,
        fact_response_fn=fact_response_fn,
        update_response_fn=success_update_response_fn,
        embedding_fn=embedding_fn,
        max_workers=1,
    )

    result_lines = [json.loads(line) for line in Path(first["results_file"]).read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(result_lines) == 2
    assert all(row["error"] is None for row in result_lines)
    assert second["scheduled_count"] == 1
    assert second["skipped_count"] == 0
    assert second["error_count"] == 0


def test_run_simulation_case_retries_fact_json_decode_with_backoff(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(backoff._sync.time, "sleep", lambda _seconds: None)
    attempts = {"count": 0}

    def fact_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return {"content": "not-json"}
        return {"content": json.dumps({"facts": ["fact-ok"]}, ensure_ascii=False)}

    def update_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        return {"content": json.dumps({"memory": [{"text": "fact-ok", "event": "ADD"}]}, ensure_ascii=False)}

    def embedding_fn(texts: list[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]

    simulation_case = SimulationCase.model_validate(
        {
            "case_id": "case-1",
            "conversation_id": "conv-1",
            "source_row_index": 1,
            "ingest_mode": "window_10",
            "rounds": [
                {"round_index": 1, "messages": [{"role": "user", "content": "hello"}], "input_text": "hello"},
            ],
        }
    )
    run_identity = SimulationRunIdentity(
        run_key="run-key",
        run_token="run-token",
        input_fingerprint="prepared-md5",
        fact_prompt_md5="fact-md5",
        update_prompt_md5="update-md5",
        request_config_token="req-token",
        results_file=tmp_path / "results.jsonl",
        summary_file=tmp_path / "summary.json",
        errors_file=tmp_path / "errors.jsonl",
    )
    prompt_spec = PromptSpec(prompt_name="prompt", prompt_file=None, prompt_text="Return JSON")

    results = run_simulation_case(
        simulation_case,
        run_identity=run_identity,
        fact_prompt_spec=prompt_spec,
        update_prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        fact_response_fn=fact_response_fn,
        update_response_fn=update_response_fn,
        embedding_fn=embedding_fn,
    )

    assert attempts["count"] == 3
    assert results[0].error is None
    assert results[0].facts == ["fact-ok"]


def test_run_simulation_case_retries_update_json_decode_with_backoff(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(backoff._sync.time, "sleep", lambda _seconds: None)
    attempts = {"count": 0}

    def fact_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        return {"content": json.dumps({"facts": ["fact-ok"]}, ensure_ascii=False)}

    def update_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return {"content": "not-json"}
        return {"content": json.dumps({"memory": [{"text": "fact-ok", "event": "ADD"}]}, ensure_ascii=False)}

    def embedding_fn(texts: list[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]

    simulation_case = SimulationCase.model_validate(
        {
            "case_id": "case-1",
            "conversation_id": "conv-1",
            "source_row_index": 1,
            "ingest_mode": "window_10",
            "rounds": [
                {"round_index": 1, "messages": [{"role": "user", "content": "hello"}], "input_text": "hello"},
            ],
        }
    )
    run_identity = SimulationRunIdentity(
        run_key="run-key",
        run_token="run-token",
        input_fingerprint="prepared-md5",
        fact_prompt_md5="fact-md5",
        update_prompt_md5="update-md5",
        request_config_token="req-token",
        results_file=tmp_path / "results.jsonl",
        summary_file=tmp_path / "summary.json",
        errors_file=tmp_path / "errors.jsonl",
    )
    prompt_spec = PromptSpec(prompt_name="prompt", prompt_file=None, prompt_text="Return JSON")

    results = run_simulation_case(
        simulation_case,
        run_identity=run_identity,
        fact_prompt_spec=prompt_spec,
        update_prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        fact_response_fn=fact_response_fn,
        update_response_fn=update_response_fn,
        embedding_fn=embedding_fn,
    )

    assert attempts["count"] == 3
    assert results[0].error is None
    assert results[0].actions == [{"text": "fact-ok", "event": "ADD", "id": "m1"}]
