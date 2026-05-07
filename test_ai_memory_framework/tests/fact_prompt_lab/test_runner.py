from __future__ import annotations

import json
from pathlib import Path

import requests

from src.fact_prompt_lab.runner import (
    build_debug_response_fn,
    build_openai_response_fn,
    build_run_identity,
    parse_facts_response,
    resolve_openai_model_name,
    resolve_openai_credentials,
    run_fact_cases_with_response_fn,
)
from src.fact_prompt_lab.schema import FactCase, PromptSpec


def test_parse_facts_response_supports_plain_json() -> None:
    assert parse_facts_response('{"facts": ["Name is John", "Likes sushi"]}') == ["Name is John", "Likes sushi"]


def test_parse_facts_response_supports_code_block_json() -> None:
    response = '```json\n{"facts": ["Lives in Shanghai"]}\n```'

    assert parse_facts_response(response) == ["Lives in Shanghai"]


def test_parse_facts_response_returns_empty_list_for_blank_response() -> None:
    assert parse_facts_response("   ") == []


def test_resolve_openai_credentials_supports_memory_env_aliases(monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_BASE", raising=False)
    monkeypatch.setenv("MEMORY_LLM_API_KEY", "secret")
    monkeypatch.setenv("MEMORY_LLM_BASE_URL", "http://example.com")

    api_key, base_url = resolve_openai_credentials()

    assert api_key == "secret"
    assert base_url == "http://example.com/v1"


def test_build_run_identity_is_stable_for_same_input_prompt_and_model(tmp_path: Path) -> None:
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text('{"fact_cases": []}', encoding="utf-8")
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Return JSON", encoding="utf-8")

    first = build_run_identity(
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_name="prompt",
        model_name="gpt-4o-mini",
    )
    second = build_run_identity(
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_name="prompt",
        model_name="gpt-4o-mini",
    )

    assert first.run_key == second.run_key
    assert first.run_token == second.run_token



def test_run_fact_cases_with_response_fn_resumes_without_duplicate_rows(tmp_path: Path) -> None:
    fact_cases = [
        FactCase(
            case_id="conv-1__chunk_001",
            conversation_id="conv-1",
            source_row_index=1,
            ingest_mode="pair_slice",
            chunk_index=1,
            messages=[{"role": "user", "content": "I like jazz"}],
            input_text="user: I like jazz\n",
        ),
        FactCase(
            case_id="conv-1__chunk_002",
            conversation_id="conv-1",
            source_row_index=1,
            ingest_mode="pair_slice",
            chunk_index=2,
            messages=[{"role": "user", "content": "I live in Shanghai"}],
            input_text="user: I live in Shanghai\n",
        ),
    ]
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Return JSON", encoding="utf-8")
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps({"fact_cases": [case.model_dump(mode="json") for case in fact_cases]}, ensure_ascii=False),
        encoding="utf-8",
    )
    prompt_spec = PromptSpec(prompt_name="prompt", prompt_file=str(prompt_file), prompt_text="Return JSON")

    first = run_fact_cases_with_response_fn(
        fact_cases=fact_cases,
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        output_dir=tmp_path,
        llm_response_fn=build_debug_response_fn(),
        max_workers=2,
    )
    second = run_fact_cases_with_response_fn(
        fact_cases=fact_cases,
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        output_dir=tmp_path,
        llm_response_fn=build_debug_response_fn(),
        max_workers=2,
    )

    result_lines = Path(first["results_file"]).read_text(encoding="utf-8").splitlines()
    assert len(result_lines) == 2
    assert first["written_count"] == 2
    assert first["skipped_count"] == 0
    assert second["written_count"] == 0
    assert second["skipped_count"] == 2
    assert first["results_file"] == second["results_file"]


def test_run_fact_cases_with_response_fn_reruns_failed_case_and_cleans_stale_rows(tmp_path: Path) -> None:
    fact_case = FactCase(
        case_id="conv-1__chunk_001",
        conversation_id="conv-1",
        source_row_index=1,
        ingest_mode="pair_slice",
        chunk_index=1,
        messages=[{"role": "user", "content": "I like jazz"}],
        input_text="user: I like jazz\n",
    )
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("Return JSON", encoding="utf-8")
    fact_cases_file = tmp_path / "fact_cases.json"
    fact_cases_file.write_text(
        json.dumps({"fact_cases": [fact_case.model_dump(mode="json")]}, ensure_ascii=False),
        encoding="utf-8",
    )
    prompt_spec = PromptSpec(prompt_name="prompt", prompt_file=str(prompt_file), prompt_text="Return JSON")

    def failing_response_fn(_messages: list[dict[str, str]]) -> dict[str, str]:
        raise RuntimeError("503 Service Unavailable")

    first = run_fact_cases_with_response_fn(
        fact_cases=[fact_case],
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        output_dir=tmp_path,
        llm_response_fn=failing_response_fn,
        max_workers=1,
    )
    second = run_fact_cases_with_response_fn(
        fact_cases=[fact_case],
        fact_cases_file=fact_cases_file,
        prompt_file=prompt_file,
        prompt_spec=prompt_spec,
        model_name="gpt-4o-mini",
        output_dir=tmp_path,
        llm_response_fn=build_debug_response_fn(),
        max_workers=1,
    )

    result_lines = Path(first["results_file"]).read_text(encoding="utf-8").splitlines()
    assert len(result_lines) == 1
    payload = json.loads(result_lines[0])
    assert payload["error"] is None
    assert second["scheduled_count"] == 1
    assert second["skipped_count"] == 0
    assert second["error_count"] == 0


def test_build_openai_response_fn_retries_retryable_503(monkeypatch) -> None:
    calls = {"count": 0}

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict[str, object]) -> None:
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                response = requests.Response()
                response.status_code = self.status_code
                raise requests.HTTPError(f"http {self.status_code}", response=response)

        def json(self) -> dict[str, object]:
            return self._payload

    def fake_post(*_args, **_kwargs):  # noqa: ANN002,ANN003
        calls["count"] += 1
        if calls["count"] < 3:
            return FakeResponse(503, {})
        return FakeResponse(200, {"choices": [{"message": {"content": '{"facts":["ok"]}'}}], "usage": {"total_tokens": 1}})

    monkeypatch.delenv("MEMORY_LLM_API_KEY", raising=False)
    monkeypatch.delenv("MEMORY_LLM_BASE_URL", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "secret")
    monkeypatch.setenv("LLM_BASE_URL", "http://example.com")
    monkeypatch.setattr("requests.post", fake_post)
    monkeypatch.setattr("time.sleep", lambda _seconds: None)

    response_fn = build_openai_response_fn("gpt-4o-mini")
    payload = response_fn([{"role": "user", "content": "Input:\nhello"}])

    assert calls["count"] == 3
    assert payload["content"] == '{"facts":["ok"]}'


def test_resolve_openai_model_name_returns_first_model_id(monkeypatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "data": [
                    {"id": "Qwen3.5-35B-A3B-FP8"},
                    {"id": "another-model"},
                ]
            }

    captured: dict[str, object] = {}

    def fake_get(url: str, headers: dict[str, str], timeout: int):  # noqa: ANN001
        captured["url"] = url
        captured["headers"] = headers
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("requests.get", fake_get)

    model_name = resolve_openai_model_name(base_url="http://127.0.0.1:8000/v1")

    assert model_name == "Qwen3.5-35B-A3B-FP8"
    assert captured["url"] == "http://127.0.0.1:8000/v1/models"
