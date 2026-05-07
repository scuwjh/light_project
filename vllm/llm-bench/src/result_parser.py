#!/usr/bin/env python3
"""
Result Parser — Merge AIPerf artifacts + GPU samples → summary.jsonl row.

AIPerf outputs:
  artifacts/{run_dir}/profile_export.jsonl   — per-request detail
  artifacts/{run_dir}/llm_metrics.csv        — aggregated metrics

GPU Sampler outputs:
  samples/{run_id}.jsonl                     — per-second GPU/system metrics

This module parses both and produces a single dict conforming to summary.jsonl schema.
"""

import csv
import json
import statistics
from pathlib import Path


def parse_aiperf_metrics(artifact_dir: str) -> dict:
    """Parse AIPerf output directory and extract key metrics.

    AIPerf writes several output files. We try multiple strategies:
    1. Parse profile_export.jsonl for per-request data (most detailed)
    2. Fallback to CSV summary files
    3. Fallback to JSON summary
    """
    artifact_path = Path(artifact_dir)
    metrics = {}

    # Strategy 1: parse profile_export.jsonl (per-request)
    export_file = artifact_path / "profile_export.jsonl"
    if export_file.exists():
        per_request = _parse_profile_export(export_file)
        if per_request:
            metrics = _aggregate_per_request(per_request)
            return metrics

    # Strategy 2: find any CSV with metrics
    for csv_file in artifact_path.glob("*.csv"):
        parsed = _parse_metrics_csv(csv_file)
        if parsed:
            metrics.update(parsed)

    # Strategy 3: find JSON summary
    for json_file in artifact_path.glob("*.json"):
        try:
            data = json.loads(json_file.read_text())
            parsed = _parse_metrics_json(data)
            if parsed:
                metrics.update(parsed)
        except (json.JSONDecodeError, KeyError):
            continue

    return metrics


def _parse_profile_export(path: Path) -> list[dict]:
    """Parse AIPerf's profile_export.jsonl — one line per request."""
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def _aggregate_per_request(records: list[dict]) -> dict:
    """Compute aggregated metrics from per-request records."""
    ttfts = []
    itls = []
    e2e_lats = []
    output_tokens = []
    input_tokens = []
    errors = 0

    for r in records:
        # AIPerf field names may vary; handle common patterns
        ttft = r.get("time_to_first_token_ms") or r.get("ttft_ms") or r.get("time_to_first_token")
        if ttft is not None:
            ttfts.append(float(ttft))

        itl = r.get("inter_token_latency_ms") or r.get("itl_ms") or r.get("inter_token_latency")
        if itl is not None:
            itls.append(float(itl))

        lat = r.get("request_latency_ms") or r.get("latency_ms") or r.get("request_latency")
        if lat is not None:
            e2e_lats.append(float(lat))

        otok = r.get("output_sequence_length") or r.get("output_tokens") or r.get("num_output_tokens")
        if otok is not None:
            output_tokens.append(int(otok))

        itok = r.get("input_sequence_length") or r.get("input_tokens") or r.get("num_input_tokens")
        if itok is not None:
            input_tokens.append(int(itok))

        if r.get("error") or r.get("status") == "error":
            errors += 1

    metrics = {"total_requests": len(records), "error_count": errors}

    if ttfts:
        metrics.update(_percentile_stats(ttfts, "ttft_ms"))
    if itls:
        metrics.update(_percentile_stats(itls, "itl_ms"))
    if e2e_lats:
        metrics.update(_percentile_stats(e2e_lats, "e2e_latency_ms"))
        # estimate throughput
        total_time_s = max(e2e_lats) / 1000 if e2e_lats else 1
        metrics["request_throughput_rps"] = round(len(records) / total_time_s, 2) if total_time_s > 0 else 0
    if output_tokens:
        metrics["avg_output_tokens"] = round(statistics.mean(output_tokens), 1)
        total_output = sum(output_tokens)
        if e2e_lats:
            total_time_s = sum(e2e_lats) / 1000
            metrics["output_throughput_tps"] = round(total_output / total_time_s, 1) if total_time_s > 0 else 0
    if input_tokens:
        metrics["avg_input_tokens"] = round(statistics.mean(input_tokens), 1)

    return metrics


def _percentile_stats(values: list[float], prefix: str) -> dict:
    """Compute avg, p50, p90, p99 for a list of values."""
    if not values:
        return {}
    s = sorted(values)
    n = len(s)
    return {
        f"{prefix}_avg": round(statistics.mean(s), 2),
        f"{prefix}_p50": round(s[int(n * 0.50)], 2),
        f"{prefix}_p90": round(s[int(n * 0.90)], 2),
        f"{prefix}_p99": round(s[int(n * 0.99)], 2),
    }


def _parse_metrics_csv(path: Path) -> dict:
    """Parse AIPerf CSV summary files (fallback)."""
    metrics = {}
    try:
        with open(path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # map common AIPerf CSV column names
                for aiperf_key, our_key in [
                    ("time_to_first_token_avg", "ttft_ms_avg"),
                    ("time_to_first_token_p50", "ttft_ms_p50"),
                    ("time_to_first_token_p90", "ttft_ms_p90"),
                    ("time_to_first_token_p99", "ttft_ms_p99"),
                    ("inter_token_latency_avg", "itl_ms_avg"),
                    ("inter_token_latency_p50", "itl_ms_p50"),
                    ("inter_token_latency_p90", "itl_ms_p90"),
                    ("inter_token_latency_p99", "itl_ms_p99"),
                    ("request_latency_avg", "e2e_latency_ms_avg"),
                    ("request_latency_p99", "e2e_latency_ms_p99"),
                    ("output_token_throughput", "output_throughput_tps"),
                    ("request_throughput", "request_throughput_rps"),
                ]:
                    val = row.get(aiperf_key)
                    if val is not None:
                        try:
                            metrics[our_key] = round(float(val), 2)
                        except ValueError:
                            pass
    except Exception:
        pass
    return metrics


def _parse_metrics_json(data: dict) -> dict:
    """Parse AIPerf JSON summary (fallback)."""
    metrics = {}
    # AIPerf JSON structure varies; try to extract what we can
    if isinstance(data, dict):
        for key, val in data.items():
            if isinstance(val, (int, float)):
                metrics[key] = val
    return metrics


# ---------------------------------------------------------------------------
# GPU sample aggregation
# ---------------------------------------------------------------------------

def parse_gpu_samples(samples_path: str) -> dict:
    """Parse GPU sampler JSONL, return aggregated resource metrics."""
    path = Path(samples_path)
    if not path.exists():
        return {}

    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    if not rows:
        return {}

    def _agg(key):
        vals = [r[key] for r in rows if key in r and r[key] is not None]
        if not vals:
            return None, None
        return round(statistics.mean(vals), 2), round(max(vals), 2)

    resource = {}
    for key, prefix in [
        ("gpu_util_pct", "gpu_util_pct"),
        ("gpu_mem_used_mb", "gpu_mem_used_mb"),
        ("gpu_temp_c", "gpu_temp_c"),
        ("gpu_power_w", "gpu_power_w"),
        ("cpu_pct", "cpu_pct"),
        ("ram_used_mb", "ram_used_mb"),
    ]:
        avg, mx = _agg(key)
        if avg is not None:
            resource[f"{prefix}_avg"] = avg
            resource[f"{prefix}_max"] = mx

    return resource


# ---------------------------------------------------------------------------
# Build a single summary row
# ---------------------------------------------------------------------------

def build_summary_row(
    test_id: str,
    config: dict,
    workload: dict,
    env: dict,
    aiperf_artifact_dir: str,
    gpu_samples_path: str,
    timestamp: str = "",
) -> dict:
    """Build one row of summary.jsonl."""
    metrics = parse_aiperf_metrics(aiperf_artifact_dir)
    resource = parse_gpu_samples(gpu_samples_path)

    return {
        "test_id": test_id,
        "timestamp": timestamp,
        "config": config,
        "workload": workload,
        "env": env,
        "metrics": metrics,
        "resource": resource,
        "resource_timeseries_file": gpu_samples_path,
    }
