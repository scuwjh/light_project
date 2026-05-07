from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GroupConfig(_StrictModel):
    """One test group inside the YAML config."""

    name: str
    vllm_command: str
    url: str
    model: str
    dimensions: int | None = None
    concurrency: list[int] | None = None
    duration: int | None = None
    warmup_requests: int | None = None
    cuda_visible_devices: str | None = None   # e.g. "0", "0,1"
    vllm_path: str | None = None              # e.g. /data/shi/.venv/bin/vllm


class DefaultsConfig(_StrictModel):
    """Global defaults section of the YAML config."""

    concurrency: list[int] = Field(default_factory=lambda: [5, 10, 30, 50])
    duration: int = 30
    warmup_requests: int = 5
    startup_timeout: int = 300
    data_file: str = "scripts/bench_embedding_queries.jsonl"
    output_file: str = "outputs/bench_embedding_results.jsonl"


class BenchConfig(_StrictModel):
    """Top-level YAML config."""

    defaults: DefaultsConfig = Field(default_factory=DefaultsConfig)
    groups: list[GroupConfig]


class ConcurrencyResult(_StrictModel):
    """Stats for one concurrency level."""

    concurrency: int
    total: int
    successful: int
    failed: int
    avg_ms: float
    p10_ms: float
    p50_ms: float
    p90_ms: float
    p99_ms: float
    max_ms: float
    qps: float
    error_rate: float


class GroupResult(_StrictModel):
    """Full result for one test group, written as one JSONL line."""

    timestamp: str
    group_name: str
    model: str
    dimensions: int | None = None
    vllm_command: str
    results: list[ConcurrencyResult] = Field(default_factory=list)
