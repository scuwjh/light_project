import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

from benchmark_core.executor.gpu_metrics import (
    aggregate_gpu_metrics,
    load_gpu_metrics_jsonl,
)


def _percentile(values: list[float], percentile: int) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    index = min(
        len(sorted_values) - 1,
        round((percentile / 100) * (len(sorted_values) - 1)),
    )
    return float(sorted_values[index])


def build_summary(
    results: list[dict], gpu_metrics_jsonl: str | Path | None = None
) -> dict:
    request_count = len(results)
    success_count = sum(1 for result in results if result.get("success"))
    failure_count = request_count - success_count
    latencies = [float(result.get("latency", 0.0)) for result in results]
    ttfts = [
        float(result["ttft"])
        for result in results
        if result.get("ttft") is not None
    ]
    total_completion_tokens = sum(
        int(result.get("completion_tokens", 0)) for result in results
    )
    sent_times = [
        datetime.fromisoformat(result["sent_at"])
        for result in results
        if result.get("sent_at")
    ]
    finished_times = [
        datetime.fromisoformat(result["finished_at"])
        for result in results
        if result.get("finished_at")
    ]
    if sent_times and finished_times:
        wall_time = (max(finished_times) - min(sent_times)).total_seconds()
    else:
        wall_time = sum(latencies)

    summary = {
        "request_count": request_count,
        "success_count": success_count,
        "failure_count": failure_count,
        "avg_latency": (sum(latencies) / len(latencies)) if latencies else 0.0,
        "p50_latency": _percentile(latencies, 50),
        "p90_latency": _percentile(latencies, 90),
        "p99_latency": _percentile(latencies, 99),
        "avg_ttft": (sum(ttfts) / len(ttfts)) if ttfts else 0.0,
        "p50_ttft": _percentile(ttfts, 50),
        "p90_ttft": _percentile(ttfts, 90),
        "p99_ttft": _percentile(ttfts, 99),
        "request_throughput": (request_count / wall_time) if wall_time else 0.0,
        "token_throughput": (
            (total_completion_tokens / wall_time) if wall_time else 0.0
        ),
    }
    if gpu_metrics_jsonl is not None:
        summary["gpu_summary"] = aggregate_gpu_metrics(
            load_gpu_metrics_jsonl(gpu_metrics_jsonl)
        )
    return summary


def load_results(results_jsonl: str | Path) -> list[dict]:
    path = Path(results_jsonl)
    results: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            results.append(json.loads(line))
    return results


def write_summary_files(output_dir: str | Path, summary: dict) -> None:
    analysis_dir = Path(output_dir)
    analysis_dir.mkdir(parents=True, exist_ok=True)

    summary_json = analysis_dir / "summary.json"
    summary_csv = analysis_dir / "summary.csv"

    summary_json.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with summary_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary.keys()))
        writer.writeheader()
        writer.writerow(summary)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成单次 run 的最小分析结果")
    parser.add_argument("--results-jsonl", required=True, help="请求级结果 JSONL 路径")
    parser.add_argument(
        "--gpu-metrics-jsonl",
        default=None,
        help="GPU 原始采样 JSONL 路径",
    )
    parser.add_argument("--output-dir", required=True, help="分析结果输出目录")
    args = parser.parse_args()

    results = load_results(args.results_jsonl)
    summary = build_summary(results, gpu_metrics_jsonl=args.gpu_metrics_jsonl)
    write_summary_files(args.output_dir, summary)


if __name__ == "__main__":
    main()
