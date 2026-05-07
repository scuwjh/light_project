from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BenchmarkModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PreparedCaseRecord(BenchmarkModel):
    conversation_id: str
    source_row_index: int
    turns: list[dict[str, Any]] = Field(default_factory=list)
    train_turns: list[dict[str, Any]] = Field(default_factory=list)
    retrieval_pool_turns: list[dict[str, Any]] = Field(default_factory=list)
    query_turns: list[dict[str, Any]] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)


class WriteRunSummary(BenchmarkModel):
    framework: str
    model_name: str
    ingest_mode: str
    run_prefix: str | None = None
    run_label: str | None = None
    conversation_results: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)


class QueryBenchmarkResult(BenchmarkModel):
    query_id: str
    conversation_id: str
    query_mode: str
    query_role: str | None = None
    query_text: str | None = None
    query_turn_index: int | None = None
    ctx_window: list[dict[str, Any]] = Field(default_factory=list)
    request_payload: dict[str, Any] = Field(default_factory=dict)
    response_items: list[dict[str, Any]] = Field(default_factory=list)
    raw_response: dict[str, Any] | list[Any] | None = None
    timing_ms: float | None = None
    error: dict[str, Any] | None = None


class ConversationBenchmarkResult(BenchmarkModel):
    conversation_id: str
    runtime_record: dict[str, Any] = Field(default_factory=dict)
    query_results: list[QueryBenchmarkResult] = Field(default_factory=list)


class FrameworkRun(BenchmarkModel):
    framework: str
    model_name: str | None = None
    ingest_mode: str | None = None
    run_prefix: str | None = None
    run_label: str | None = None
    write_summary: WriteRunSummary | None = None
    conversations: list[ConversationBenchmarkResult] = Field(default_factory=list)


class BenchmarkReport(BenchmarkModel):
    source_file: str
    generated_at: str
    config: dict[str, Any] = Field(default_factory=dict)
    framework_runs: list[FrameworkRun] = Field(default_factory=list)
