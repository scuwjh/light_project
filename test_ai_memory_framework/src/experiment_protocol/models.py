from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ProtocolModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TurnRecord(ProtocolModel):
    turn_id: str
    turn_index: int
    role: Literal["user", "assistant"]
    content: str
    start_message_index: int | None = None
    end_message_index: int | None = None
    timestamp_ms: float | None = None
    end_timestamp_ms: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationSplit(ProtocolModel):
    conversation_id: str
    source_row_index: int
    turns: list[TurnRecord]
    train_turns: list[TurnRecord]
    retrieval_pool_turns: list[TurnRecord]
    query_turns: list[TurnRecord]
    split_mode: Literal["fixed_900_100", "adaptive_ratio"]
    stats: dict[str, Any] = Field(default_factory=dict)


class WriteRunRecord(ProtocolModel):
    experiment_unit: str
    framework: str
    model_name: str
    ingest_mode: str
    dataset_manifest_path: str
    conversation_count: int
    raw_storage_path: str
    conversation_results: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)


class RetrievalRunRecord(ProtocolModel):
    query_id: str
    conversation_id: str
    strategy_id: str
    strategy_version: str
    query_role: Literal["user", "assistant"]
    query_text: str | None = None
    query_turn_index: int | None = None
    ctx_window: list[dict[str, Any]] = Field(default_factory=list)
    request_payload: dict[str, Any] = Field(default_factory=dict)
    response_items: list[dict[str, Any]] = Field(default_factory=list)
    raw_response: dict[str, Any] | list[Any] | None = None
    timing_ms: float | None = None
    error: dict[str, Any] | None = None


class UIViewModel(ProtocolModel):
    query_id: str
    conversation_id: str
    ctx_window: list[dict[str, Any]] = Field(default_factory=list)
    experiment_cards: list[dict[str, Any]] = Field(default_factory=list)
