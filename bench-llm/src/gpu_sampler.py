#!/usr/bin/env python3
"""
GPU & System Metrics Sampler
Runs on the SERVER side. Collects nvidia-smi + psutil metrics at fixed intervals.
Writes JSONL to stdout or file. Stops gracefully on SIGTERM/SIGINT.

Usage:
    python gpu_sampler.py -o /tmp/bench_samples.jsonl -i 1
    python gpu_sampler.py -o /tmp/bench_samples.jsonl -i 1 --gpu-ids 0,1
    python gpu_sampler.py  # defaults: stdout, 1s interval, all GPUs
"""

import argparse
import json
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None

# nvidia-smi query fields — order must match _parse_gpu_line()
NVIDIA_SMI_QUERY = (
    "index,utilization.gpu,memory.used,memory.total,"
    "temperature.gpu,power.draw,clocks.current.sm,pcie.link.gen.current"
)

_running = True


def _handle_signal(signum, frame):
    global _running
    _running = False


# ── nvidia-smi parsing ───────────────────────────────────────────────────────

def _safe_float(s: str) -> float:
    try:
        return round(float(s), 2)
    except (ValueError, TypeError):
        return 0.0


def _parse_gpu_line(parts: list[str]) -> dict:
    """Parse one CSV line from nvidia-smi (matches NVIDIA_SMI_QUERY field order)."""
    # parts: index, util, mem_used, mem_total, temp, power, sm_clk, pcie_gen
    return {
        "gpu_index":        int(parts[0]) if parts[0].strip().isdigit() else -1,
        "gpu_util_pct":     _safe_float(parts[1]),
        "gpu_mem_used_mb":  _safe_float(parts[2]),
        "gpu_mem_total_mb": _safe_float(parts[3]),
        "gpu_temp_c":       _safe_float(parts[4]),
        "gpu_power_w":      _safe_float(parts[5]),
        "gpu_sm_mhz":       _safe_float(parts[6]),
        "gpu_pcie_gen":     _safe_float(parts[7]) if len(parts) > 7 else 0.0,
    }


def parse_nvidia_smi(gpu_ids: list[int] | None = None) -> list[dict]:
    """Query nvidia-smi for specified GPU indices (or all GPUs if None/empty).

    Uses nvidia-smi --id=<list> so only those physical GPU indices are queried,
    independent of CUDA_VISIBLE_DEVICES remapping inside the server process.
    """
    cmd = [
        "nvidia-smi",
        f"--query-gpu={NVIDIA_SMI_QUERY}",
        "--format=csv,nounits,noheader",
    ]
    if gpu_ids:
        cmd += [f"--id={','.join(str(g) for g in gpu_ids)}"]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            return []
        gpus = []
        for line in result.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 7:
                continue
            gpus.append(_parse_gpu_line(parts))
        return gpus
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []


# ── vLLM /metrics scraping ───────────────────────────────────────────────────

# Metrics to extract from vLLM Prometheus endpoint.
# Each entry: (output_key, prometheus_metric_name_substring)
_VLLM_METRICS = [
    ("vllm_kv_cache_usage",           "vllm:kv_cache_usage_perc"),
    ("vllm_prefix_cache_queries",     "vllm:prefix_cache_queries_total"),
    ("vllm_prefix_cache_hits",        "vllm:prefix_cache_hits_total"),
    ("vllm_ext_prefix_cache_queries", "vllm:external_prefix_cache_queries_total"),
    ("vllm_ext_prefix_cache_hits",    "vllm:external_prefix_cache_hits_total"),
]


def collect_vllm_metrics(url: str) -> dict:
    """Scrape vLLM Prometheus /metrics endpoint and extract cache-related metrics.

    Returns a dict with typed float values, or empty dict on any error.
    The url should point to http://localhost:{port}/metrics on the server host.
    """
    if not url:
        return {}
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            body = resp.read().decode("utf-8")
    except (urllib.error.URLError, OSError, TimeoutError):
        return {}

    result = {}
    for out_key, metric_name in _VLLM_METRICS:
        for line in body.splitlines():
            # Skip comment lines; match metric name at start of line
            if line.startswith("#"):
                continue
            if metric_name not in line:
                continue
            # Line format: metric_name{labels} value
            parts = line.rsplit(" ", 1)
            if len(parts) == 2:
                try:
                    result[out_key] = float(parts[1])
                except ValueError:
                    pass
                break  # take first match per metric

    # Compute hit rate if both counters present
    q = result.get("vllm_prefix_cache_queries", 0.0)
    h = result.get("vllm_prefix_cache_hits", 0.0)
    if q > 0:
        result["vllm_prefix_cache_hit_rate"] = round(h / q, 4)
    else:
        result["vllm_prefix_cache_hit_rate"] = 0.0

    return result


# ── System metrics ───────────────────────────────────────────────────────────

def collect_system_metrics() -> dict:
    """Collect CPU / RAM / Disk IO / Network IO via psutil."""
    if psutil is None:
        return {}

    vm = psutil.virtual_memory()
    metrics = {
        "cpu_pct":      psutil.cpu_percent(interval=None),
        "ram_used_mb":  round(vm.used / 1048576),
        "ram_total_mb": round(vm.total / 1048576),
    }
    try:
        dio = psutil.disk_io_counters()
        if dio:
            metrics["disk_read_bytes"]  = dio.read_bytes
            metrics["disk_write_bytes"] = dio.write_bytes
    except Exception:
        pass
    try:
        nio = psutil.net_io_counters()
        if nio:
            metrics["net_sent_bytes"] = nio.bytes_sent
            metrics["net_recv_bytes"] = nio.bytes_recv
    except Exception:
        pass
    return metrics


# ── Sample once ──────────────────────────────────────────────────────────────

def sample_once(prev_sys: dict | None,
                gpu_ids: list[int] | None = None,
                vllm_metrics_url: str = "") -> tuple[list[dict], dict]:
    """Take one sample. Returns (list_of_rows, current_sys_snapshot).

    One row per queried GPU (or one system-only row when no GPU is detected).
    vLLM cache metrics (if url provided) are merged into every row.
    """
    ts = time.time()
    gpus = parse_nvidia_smi(gpu_ids)
    sys_metrics = collect_system_metrics()
    vllm_metrics = collect_vllm_metrics(vllm_metrics_url)

    # Compute MB/s rates from cumulative byte counters
    rates = {}
    if prev_sys and sys_metrics:
        dt = 1.0  # good enough at 1 s intervals
        for raw_key, rate_key in [
            ("disk_read_bytes",  "disk_read_mbs"),
            ("disk_write_bytes", "disk_write_mbs"),
            ("net_sent_bytes",   "net_sent_mbs"),
            ("net_recv_bytes",   "net_recv_mbs"),
        ]:
            cur  = sys_metrics.get(raw_key, 0)
            prev = prev_sys.get(raw_key, 0)
            if cur >= prev:
                rates[rate_key] = round((cur - prev) / 1048576 / dt, 2)

    # Drop raw byte counters from row output; keep rates
    sys_merged = {k: v for k, v in sys_metrics.items() if not k.endswith("_bytes")}
    sys_merged.update(rates)

    rows = []
    if not gpus:
        rows.append({"ts": ts, "gpu_index": -1, **sys_merged, **vllm_metrics})
    else:
        for gpu in gpus:
            rows.append({"ts": ts, **gpu, **sys_merged, **vllm_metrics})

    return rows, sys_metrics


# ── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="GPU & System Metrics Sampler")
    parser.add_argument(
        "--output", "-o", type=str, default="-",
        help="Output file path, or - for stdout",
    )
    parser.add_argument(
        "--interval", "-i", type=float, default=1.0,
        help="Sampling interval in seconds (default: 1.0)",
    )
    parser.add_argument(
        "--gpu-ids", "-g", type=str, default="",
        help=(
            "Comma-separated physical GPU indices to monitor, e.g. '0' or '0,1,2,3'. "
            "These are the physical nvidia-smi indices, NOT CUDA_VISIBLE_DEVICES offsets. "
            "Leave empty to monitor all GPUs on the host."
        ),
    )
    parser.add_argument(
        "--vllm-metrics-url", type=str, default="",
        help="vLLM Prometheus metrics URL, e.g. http://localhost:8003/metrics. "
             "When set, prefix cache hit rate and KV cache usage are sampled each interval.",
    )
    args = parser.parse_args()

    # Parse --gpu-ids
    gpu_ids: list[int] | None = None
    if args.gpu_ids.strip():
        try:
            gpu_ids = [int(x.strip()) for x in args.gpu_ids.split(",") if x.strip()]
        except ValueError:
            print(f"[gpu_sampler] ERROR: invalid --gpu-ids '{args.gpu_ids}'", file=sys.stderr)
            sys.exit(1)

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    # Prime psutil CPU % counter (first call always returns 0.0)
    if psutil:
        psutil.cpu_percent(interval=None)

    gpu_label = f"GPU[{args.gpu_ids}]" if gpu_ids else "all GPUs"
    vllm_url = args.vllm_metrics_url.strip()
    print(
        f"[gpu_sampler] started  interval={args.interval}s  monitoring={gpu_label}"
        + (f"  vllm_metrics={vllm_url}" if vllm_url else ""),
        file=sys.stderr,
    )

    out_file = None
    if args.output != "-":
        out_file = open(args.output, "a", buffering=1)  # line-buffered
        dest = out_file
    else:
        dest = sys.stdout

    prev_sys = collect_system_metrics()
    sample_count = 0

    while _running:
        t0 = time.time()
        rows, prev_sys = sample_once(prev_sys, gpu_ids, vllm_url)
        for row in rows:
            dest.write(json.dumps(row, ensure_ascii=False) + "\n")
            dest.flush()
        sample_count += len(rows)

        elapsed = time.time() - t0
        sleep_time = max(0.0, args.interval - elapsed)
        deadline = time.time() + sleep_time
        while _running and time.time() < deadline:
            time.sleep(min(0.1, deadline - time.time()))

    if out_file:
        out_file.close()

    print(f"[gpu_sampler] stopped. {sample_count} samples written.", file=sys.stderr)


if __name__ == "__main__":
    main()
