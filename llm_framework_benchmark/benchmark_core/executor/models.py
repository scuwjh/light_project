from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class RunMetadata:
    run_id: str
    plan_id: str
    plan_version: str
    dataset_id: str
    started_at: str
    finished_at: str | None
    server_base_url: str
    model_info: list[dict]
    mode: str
    output_files: dict[str, str]
    tags: dict[str, str]
    server_config: dict[str, Any]

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "plan_id": self.plan_id,
            "plan_version": self.plan_version,
            "dataset_id": self.dataset_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "server_base_url": self.server_base_url,
            "model_info": self.model_info,
            "mode": self.mode,
            "output_files": self.output_files,
            "tags": self.tags,
            "server_config": self.server_config,
        }


@dataclass(slots=True)
class RequestResult:
    request_id: str
    data_id: str
    profile_id: str
    scheduled_at: int
    sent_at: str
    finished_at: str
    latency: float
    ttft: float | None
    status_code: int | None
    success: bool
    error_type: str | None
    error_message: str | None
    prompt_tokens: int
    completion_tokens: int
    response_ref: str | None
    output_text: str | None
    raw_response: dict[str, Any] | None = None

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "data_id": self.data_id,
            "profile_id": self.profile_id,
            "scheduled_at": self.scheduled_at,
            "sent_at": self.sent_at,
            "finished_at": self.finished_at,
            "latency": self.latency,
            "ttft": self.ttft,
            "status_code": self.status_code,
            "success": self.success,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "response_ref": self.response_ref,
            "output_text": self.output_text,
        }


@dataclass(slots=True)
class SummaryMetrics:
    request_count: int
    success_count: int
    failure_count: int
    avg_latency: float
    p50_latency: float
    p90_latency: float
    p99_latency: float
    avg_ttft: float
    p50_ttft: float
    p90_ttft: float
    p99_ttft: float
    request_throughput: float
    token_throughput: float
    gpu_summary: dict[str, Any] | None = None

    def to_dict(self) -> dict:
        return {
            "request_count": self.request_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "avg_latency": self.avg_latency,
            "p50_latency": self.p50_latency,
            "p90_latency": self.p90_latency,
            "p99_latency": self.p99_latency,
            "avg_ttft": self.avg_ttft,
            "p50_ttft": self.p50_ttft,
            "p90_ttft": self.p90_ttft,
            "p99_ttft": self.p99_ttft,
            "request_throughput": self.request_throughput,
            "token_throughput": self.token_throughput,
            "gpu_summary": self.gpu_summary,
        }
