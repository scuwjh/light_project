#!/usr/bin/env python3
"""
GPU & System Metrics Sampler
Runs on the SERVER side. Collects nvidia-smi + psutil metrics at fixed intervals.
Writes JSONL to stdout or file. Stops gracefully on SIGTERM/SIGINT.

Usage:
    python gpu_sampler.py --output /tmp/bench_samples.jsonl --interval 1
    python gpu_sampler.py  # defaults: stdout, 1s interval
"""

import argparse
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None

NVIDIA_SMI_QUERY = (
    "gpu_util,memory.used,memory.total,temperature.gpu,"
    "power.draw,clocks.current.sm,pcie.link.gen.current"
)

_running = True


def _handle_signal(signum, frame):
    global _running
    _running = False


def parse_nvidia_smi() -> list[dict]:
    """Call nvidia-smi once, return a list of dicts (one per GPU)."""
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                f"--query-gpu={NVIDIA_SMI_QUERY}",
                "--format=csv,nounits,noheader",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            return []

        gpus = []
        for line in result.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 7:
                continue
            gpus.append(
                {
                    "gpu_util_pct": _safe_float(parts[0]),
                    "gpu_mem_used_mb": _safe_float(parts[1]),
                    "gpu_mem_total_mb": _safe_float(parts[2]),
                    "gpu_temp_c": _safe_float(parts[3]),
                    "gpu_power_w": _safe_float(parts[4]),
                    "gpu_sm_mhz": _safe_float(parts[5]),
                    "gpu_pcie_gen": _safe_float(parts[6]),
                }
            )
        return gpus
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []


def collect_system_metrics() -> dict:
    """Collect CPU / RAM / Disk IO / Network IO via psutil."""
    if psutil is None:
        return {}

    vm = psutil.virtual_memory()
    metrics = {
        "cpu_pct": psutil.cpu_percent(interval=None),
        "ram_used_mb": round(vm.used / 1048576),
        "ram_total_mb": round(vm.total / 1048576),
    }

    try:
        dio = psutil.disk_io_counters()
        if dio:
            metrics["disk_read_bytes"] = dio.read_bytes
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


def sample_once(prev_sys: dict | None) -> list[dict]:
    """Take one sample. Returns list of rows (one per GPU, system metrics merged)."""
    ts = time.time()
    gpus = parse_nvidia_smi()
    sys_metrics = collect_system_metrics()

    # compute disk/net rates from delta
    rates = {}
    if prev_sys and sys_metrics:
        dt = 1.0  # approximate; close enough for 1s intervals
        for key, rate_key in [
            ("disk_read_bytes", "disk_read_mbs"),
            ("disk_write_bytes", "disk_write_mbs"),
            ("net_sent_bytes", "net_sent_mbs"),
            ("net_recv_bytes", "net_recv_mbs"),
        ]:
            cur = sys_metrics.get(key, 0)
            prev = prev_sys.get(key, 0)
            if cur >= prev:
                rates[rate_key] = round((cur - prev) / 1048576 / dt, 2)

    rows = []
    if not gpus:
        # no GPU detected — emit system-only row
        row = {"ts": ts, "gpu_index": -1}
        row.update({k: v for k, v in sys_metrics.items() if not k.endswith("_bytes")})
        row.update(rates)
        rows.append(row)
    else:
        for i, gpu in enumerate(gpus):
            row = {"ts": ts, "gpu_index": i}
            row.update(gpu)
            row.update(
                {k: v for k, v in sys_metrics.items() if not k.endswith("_bytes")}
            )
            row.update(rates)
            rows.append(row)

    return rows, sys_metrics


def _safe_float(s: str) -> float:
    try:
        return round(float(s), 2)
    except (ValueError, TypeError):
        return 0.0


def main():
    parser = argparse.ArgumentParser(description="GPU & System Metrics Sampler")
    parser.add_argument(
        "--output", "-o", type=str, default="-", help="Output file path, or - for stdout"
    )
    parser.add_argument(
        "--interval", "-i", type=float, default=1.0, help="Sampling interval in seconds"
    )
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    # prime psutil CPU counter (first call always returns 0)
    if psutil:
        psutil.cpu_percent(interval=None)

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
        rows, prev_sys = sample_once(prev_sys)
        for row in rows:
            line = json.dumps(row, ensure_ascii=False)
            dest.write(line + "\n")
            dest.flush()
        sample_count += len(rows)

        elapsed = time.time() - t0
        sleep_time = max(0, args.interval - elapsed)
        # interruptible sleep
        deadline = time.time() + sleep_time
        while _running and time.time() < deadline:
            time.sleep(min(0.1, deadline - time.time()))

    if out_file:
        out_file.close()

    print(f"[gpu_sampler] stopped. {sample_count} samples written.", file=sys.stderr)


if __name__ == "__main__":
    main()
