from __future__ import annotations

from typing import Any

from pydantic import Field

from src.benchmark_models import BenchmarkModel


class SimulationRound(BenchmarkModel):
    round_index: int
    messages: list[dict[str, Any]] = Field(default_factory=list)
    input_text: str


class SimulationCase(BenchmarkModel):
    case_id: str
    conversation_id: str
    source_row_index: int
    ingest_mode: str
    window_size: int = 10
    user_id: str | None = None
    bot_id: str | None = None
    user_name: str | None = None
    assistant_name: str | None = None
    bot_prompt: str | None = None
    rounds: list[SimulationRound] = Field(default_factory=list)


class SimulationRoundResult(BenchmarkModel):
    run_key: str
    run_token: str
    case_id: str
    conversation_id: str
    round_index: int
    fact_prompt_name: str
    fact_prompt_file: str | None = None
    update_prompt_name: str
    update_prompt_file: str | None = None
    model_name: str
    ingest_mode: str
    window_size: int = 10
    bot_prompt: str | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
    input_text: str
    facts: list[str] = Field(default_factory=list)
    fact_raw_response: str = ""
    retrieved_memories_by_fact: list[dict[str, Any]] = Field(default_factory=list)
    retrieved_old_memories: list[dict[str, Any]] = Field(default_factory=list)
    update_prompt_text: str = ""
    update_raw_response: str = ""
    actions: list[dict[str, Any]] = Field(default_factory=list)
    memory_before: list[dict[str, Any]] = Field(default_factory=list)
    memory_after: list[dict[str, Any]] = Field(default_factory=list)
    anchor_after: dict[str, Any] | None = None
    write_api_response: dict[str, Any] | None = None
    latency_ms: float | None = None
    usage: dict[str, Any] | None = None
    error: str | None = None
    error_stage: str | None = None
    error_detail: dict[str, Any] | None = None
