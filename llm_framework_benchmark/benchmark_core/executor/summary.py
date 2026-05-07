from datetime import datetime

from benchmark_core.executor.models import SummaryMetrics


def _percentile(values: list[float], percentile: int) -> float:
    if not values:
        return 0.0
    index = min(len(values) - 1, round((percentile / 100) * (len(values) - 1)))
    return float(values[index])


def compute_summary(results: list, gpu_summary: dict | None = None) -> SummaryMetrics:
    request_count = len(results)
    success_count = sum(1 for result in results if result.success)
    failure_count = request_count - success_count

    latencies = sorted(result.latency for result in results)
    ttfts = sorted(result.ttft for result in results if result.ttft is not None)
    total_completion_tokens = sum(result.completion_tokens for result in results)
    sent_times = [
        datetime.fromisoformat(result.sent_at)
        for result in results
        if result.sent_at
    ]
    finished_times = [
        datetime.fromisoformat(result.finished_at)
        for result in results
        if result.finished_at
    ]
    if sent_times and finished_times:
        total_duration = (max(finished_times) - min(sent_times)).total_seconds()
    else:
        total_duration = sum(result.latency for result in results)

    avg_latency = float(sum(latencies) / len(latencies)) if latencies else 0.0
    avg_ttft = float(sum(ttfts) / len(ttfts)) if ttfts else 0.0

    return SummaryMetrics(
        request_count=request_count,
        success_count=success_count,
        failure_count=failure_count,
        avg_latency=avg_latency,
        p50_latency=_percentile(latencies, 50),
        p90_latency=_percentile(latencies, 90),
        p99_latency=_percentile(latencies, 99),
        avg_ttft=avg_ttft,
        p50_ttft=_percentile(ttfts, 50),
        p90_ttft=_percentile(ttfts, 90),
        p99_ttft=_percentile(ttfts, 99),
        request_throughput=(request_count / total_duration) if total_duration else 0.0,
        token_throughput=(
            total_completion_tokens / total_duration if total_duration else 0.0
        ),
        gpu_summary=gpu_summary,
    )
