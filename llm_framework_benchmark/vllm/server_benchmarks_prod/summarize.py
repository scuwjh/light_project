#!/usr/bin/env python3
"""Summarize benchmark results into a CSV file and generate histograms."""

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

RESULTS_DIR = Path(__file__).parent
OUTPUT_CSV = RESULTS_DIR / "summary.csv"
HIST_DIR = RESULTS_DIR / "histograms"

METRICS = [
    "avg_latency",
    "p50_latency",
    "p90_latency",
    "p99_latency",
    "throughput",
    "request_throughput",
    "time_to_first_token",
    "gpu_util_avg",
    "gpu_util_max",
    "mem_used_avg_mb",
    "mem_used_max_mb",
    "mem_total_mb",
]

HIST_FIELDS = ["latencies", "ttfts", "prompt_tokens", "output_tokens", "flexible_output_tokens"]
HIST_LABELS = {
    "latencies": ("Latency (s)", "Count"),
    "ttfts": ("Time to First Token (s)", "Count"),
    "prompt_tokens": ("Prompt Tokens", "Count"),
    "output_tokens": ("Output Tokens", "Count"),
    "flexible_output_tokens": ("Flexible Output Tokens", "Count"),
}


def plot_histograms(data_arrays: dict, title: str, out_path: Path):
    fig, axes = plt.subplots(2, 3, figsize=(18, 8))
    fig.suptitle(title, fontsize=10, wrap=True)
    for ax, field in zip(axes.flat, HIST_FIELDS):
        arr = data_arrays.get(field)
        if not arr:
            ax.set_visible(False)
            continue
        a = np.array(arr)
        ax.hist(a, bins=50, edgecolor="none", alpha=0.8)
        xlabel, ylabel = HIST_LABELS[field]
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title(
            f"{field}  (n={len(a)}, avg={np.mean(a):.3g}, p50={np.percentile(a, 50):.3g}, p99={np.percentile(a, 99):.3g})"
        )
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


rows = []

for json_file in sorted(RESULTS_DIR.rglob("*.json")):
    with open(json_file) as f:
        data = json.load(f)

    metadata = data.get("metadata", {})
    model = metadata.get("model", "")
    concurrency = metadata.get("concurrency", "")

    rel = json_file.relative_to(RESULTS_DIR)
    benchmark_name = json_file.stem

    for i, result in enumerate(data.get("results", [])):
        config = result.get("config", {})
        row = {
            "file": str(rel),
            "model": model,
            "concurrency": concurrency,
            "benchmark": benchmark_name,
        }
        for k, v in config.items():
            if not isinstance(v, list):
                row[f"config_{k}"] = v
        for metric in METRICS:
            row[metric] = result.get(metric, "")
        rows.append(row)

        # Build histogram title from config
        config_str = ", ".join(
            f"{k}={v}" for k, v in config.items() if not isinstance(v, list)
        )
        hist_title = f"{benchmark_name} | {config_str} | concurrency={concurrency}"
        suffix = f"_result{i}" if len(data.get("results", [])) > 1 else ""
        hist_path = HIST_DIR / rel.parent / f"{benchmark_name}{suffix}_hist.png"

        data_arrays = {f: result.get(f, []) for f in HIST_FIELDS}
        if any(data_arrays.values()):
            plot_histograms(data_arrays, hist_title, hist_path)
            print(f"  histogram -> {hist_path.relative_to(RESULTS_DIR)}")

if not rows:
    print("No results found.")
    exit(1)

fieldnames = []
seen = set()
for row in rows:
    for k in row:
        if k not in seen:
            fieldnames.append(k)
            seen.add(k)

with open(OUTPUT_CSV, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)

print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}")
