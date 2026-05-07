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

    AIPerf writes several output files. We try strategies in order:
    0. profile_export_aiperf.json — aiperf's own aggregate summary (most accurate)
    1. profile_export.jsonl       — per-request detail (fallback)
    2. *.csv                      — CSV summary files
    3. *.json                     — other JSON summaries
    """
    artifact_path = Path(artifact_dir)

    # Strategy 0: aiperf aggregate JSON (preferred — already has p50/p90/p99)
    aiperf_json = artifact_path / "profile_export_aiperf.json"
    if aiperf_json.exists():
        parsed = _parse_aiperf_json_summary(aiperf_json)
        if parsed:
            return parsed

    # Strategy 1: parse profile_export.jsonl (per-request)
    export_file = artifact_path / "profile_export.jsonl"
    if export_file.exists():
        per_request = _parse_profile_export(export_file)
        if per_request:
            return _aggregate_per_request(per_request)

    metrics = {}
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


def _parse_aiperf_json_summary(path: Path) -> dict:
    """Parse aiperf's profile_export_aiperf.json — pre-aggregated by aiperf itself."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    def _v(key, stat="avg"):
        node = data.get(key)
        if isinstance(node, dict):
            return node.get(stat)
        if isinstance(node, (int, float)):
            return float(node)
        return None

    metrics = {}

    # TTFT
    for stat in ("avg", "p50", "p90", "p99"):
        v = _v("time_to_first_token", stat)
        if v is not None:
            metrics[f"ttft_ms_{stat}"] = round(v, 2)

    # ITL
    for stat in ("avg", "p50", "p90", "p99"):
        v = _v("inter_token_latency", stat)
        if v is not None:
            metrics[f"itl_ms_{stat}"] = round(v, 2)

    # E2E latency
    for stat in ("avg", "p50", "p90", "p99"):
        v = _v("request_latency", stat)
        if v is not None:
            metrics[f"e2e_latency_ms_{stat}"] = round(v, 2)

    # Throughput
    v = _v("output_token_throughput")
    if v is not None:
        metrics["output_throughput_tps"] = round(v, 1)
    v = _v("request_throughput")
    if v is not None:
        metrics["request_throughput_rps"] = round(v, 3)

    # Token counts
    v = _v("output_sequence_length")
    if v is not None:
        metrics["avg_output_tokens"] = round(v, 1)
    v = _v("input_sequence_length")
    if v is not None:
        metrics["avg_input_tokens"] = round(v, 1)

    # Request count + benchmark duration
    v = _v("request_count")
    if v is not None:
        metrics["total_requests"] = int(round(v))
    v = _v("benchmark_duration")
    if v is not None:
        metrics["benchmark_duration_s"] = round(v, 1)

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

# ---------------------------------------------------------------------------
# Output / input token distribution
# ---------------------------------------------------------------------------

def _metric_value(v) -> float | None:
    """Extract numeric value from aiperf metric (may be dict with 'value' key or plain number)."""
    if isinstance(v, dict):
        return v.get("value")
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _token_dist_stats(values: list[int]) -> dict:
    s = sorted(values)
    n = len(s)
    return {
        "count": n,
        "min": s[0],
        "max": s[-1],
        "avg": round(statistics.mean(s), 1),
        "p50": s[int(n * 0.50)],
        "p90": s[int(n * 0.90)],
        "p99": s[int(n * 0.99)],
        "histogram": _histogram(s),
    }


def _histogram(values: list[int], bins: int = 20) -> list[dict]:
    if not values:
        return []
    lo, hi = values[0], values[-1]
    if lo == hi:
        return [{"label": str(lo), "count": len(values)}]
    step = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        idx = min(int((v - lo) / step), bins - 1)
        counts[idx] += 1
    return [{"label": f"{int(lo + i * step)}-{int(lo + (i + 1) * step)}", "count": c}
            for i, c in enumerate(counts)]


def parse_token_distribution(artifact_dir: str) -> dict:
    """Parse per-request OSL/ISL distribution from profile_export.jsonl.

    Returns a dict with 'osl' and 'isl' sub-dicts, each containing:
      count, min, max, avg, p50, p90, p99, histogram (20 bins).
    """
    path = Path(artifact_dir) / "profile_export.jsonl"
    if not path.exists():
        return {}

    osls: list[int] = []
    isls: list[int] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            # skip warmup phase records
            if r.get("metadata", {}).get("benchmark_phase") == "warmup":
                continue
            m = r.get("metrics", {})
            osl = _metric_value(m.get("output_sequence_length") or m.get("output_token_count"))
            if osl is not None:
                osls.append(int(osl))
            isl = _metric_value(m.get("input_sequence_length"))
            if isl is not None:
                isls.append(int(isl))

    result = {}
    if osls:
        result["osl"] = _token_dist_stats(osls)
    if isls:
        result["isl"] = _token_dist_stats(isls)
    return result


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
    outputs_file: str = "",
    timestamp: str = "",
) -> dict:
    """Build one row of summary.jsonl."""
    metrics = parse_aiperf_metrics(aiperf_artifact_dir)
    resource = parse_gpu_samples(gpu_samples_path)
    token_dist = parse_token_distribution(aiperf_artifact_dir)

    return {
        "test_id": test_id,
        "timestamp": timestamp,
        "config": config,
        "workload": workload,
        "env": env,
        "metrics": metrics,
        "resource": resource,
        "token_dist": token_dist,
        "resource_timeseries_file": gpu_samples_path,
        "outputs_file": outputs_file,
    }
