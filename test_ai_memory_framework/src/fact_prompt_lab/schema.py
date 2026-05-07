from __future__ import annotations

from typing import Any

from pydantic import Field

from src.benchmark_models import BenchmarkModel


class PromptSpec(BenchmarkModel):
    prompt_name: str
    prompt_file: str | None = None
    prompt_text: str


class FactCase(BenchmarkModel):
    case_id: str
    conversation_id: str
    source_row_index: int
    ingest_mode: str
    chunk_index: int
    messages: list[dict[str, Any]] = Field(default_factory=list)
    input_text: str


class FactRunResult(BenchmarkModel):
    run_key: str | None = None
    run_token: str | None = None
    case_id: str
    conversation_id: str
    prompt_name: str
    prompt_file: str | None = None
    model_name: str
    ingest_mode: str
    messages: list[dict[str, Any]] = Field(default_factory=list)
    input_text: str
    raw_response: str
    facts: list[str] = Field(default_factory=list)
    latency_ms: float | None = None
    usage: dict[str, Any] | None = None
    error: str | None = None
