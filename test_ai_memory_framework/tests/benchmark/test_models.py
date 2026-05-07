from __future__ import annotations

from src.benchmark_models import BenchmarkReport


def test_benchmark_report_models_require_query_modes_and_framework_runs() -> None:
    report = BenchmarkReport(
        source_file="sample.jsonl",
        generated_at="2026-03-11T00:00:00+00:00",
        config={"query_modes": ["query_only", "ctx_plus_query"]},
        framework_runs=[],
    )

    assert report.config["query_modes"] == ["query_only", "ctx_plus_query"]
