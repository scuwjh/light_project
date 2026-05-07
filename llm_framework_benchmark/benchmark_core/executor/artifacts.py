import json
from pathlib import Path

from benchmark_core.executor.models import RequestResult, RunMetadata, SummaryMetrics


class RunArtifactsWriter:
    def __init__(self, base_dir: str | Path, run_id: str):
        self.base_dir = Path(base_dir)
        self.run_id = run_id
        self.run_dir = self.base_dir / f"run_id_{run_id}"
        self.responses_dir = self.run_dir / "responses"
        self.run_json_path = self.run_dir / "run.json"
        self.results_jsonl_path = self.run_dir / "results.jsonl"
        self.summary_json_path = self.run_dir / "summary.json"
        self.errors_jsonl_path = self.run_dir / "errors.jsonl"
        self.gpu_metrics_jsonl_path = self.run_dir / "gpu_metrics.jsonl"

    def initialize(self, metadata: RunMetadata) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.responses_dir.mkdir(parents=True, exist_ok=True)
        metadata.output_files = {
            "run_json": str(self.run_json_path),
            "results_jsonl": str(self.results_jsonl_path),
            "summary_json": str(self.summary_json_path),
            "errors_jsonl": str(self.errors_jsonl_path),
            "gpu_metrics_jsonl": str(self.gpu_metrics_jsonl_path),
            "responses_dir": str(self.responses_dir),
        }
        self.run_json_path.write_text(
            json.dumps(metadata.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if not self.results_jsonl_path.exists():
            self.results_jsonl_path.write_text("", encoding="utf-8")
        if not self.gpu_metrics_jsonl_path.exists():
            self.gpu_metrics_jsonl_path.write_text("", encoding="utf-8")

    def write_run_metadata(self, metadata: RunMetadata) -> None:
        self.run_json_path.write_text(
            json.dumps(metadata.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def append_result(self, result: RequestResult) -> None:
        if result.raw_response is not None and result.response_ref is None:
            response_path = self.responses_dir / f"{result.request_id}.json"
            response_path.write_text(
                json.dumps(result.raw_response, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            result.response_ref = f"responses/{result.request_id}.json"
        with self.results_jsonl_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(result.to_dict(), ensure_ascii=False) + "\n")

    def append_error(self, result: RequestResult) -> None:
        with self.errors_jsonl_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(result.to_dict(), ensure_ascii=False) + "\n")

    def write_summary(self, summary: SummaryMetrics) -> None:
        self.summary_json_path.write_text(
            json.dumps(summary.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
