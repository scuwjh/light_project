#!/usr/bin/env python3
"""
Compare TensorRT-LLM and vLLM benchmark results for Qwen2.5-7B-Instruct
"""

import json
import os
import sys
from pathlib import Path

# Get script directory and construct relative paths
script_dir = Path(__file__).parent
project_root = script_dir.parent

# Read TensorRT-LLM results
trtllm_file = script_dir / "trtllm-bench/results/concurrency_benchmark.json"
if not trtllm_file.exists():
    print(f"Error: TensorRT-LLM results file not found: {trtllm_file}")
    sys.exit(1)

with open(trtllm_file, "r") as f:
    trtllm_data = json.load(f)

# Map vLLM results by configuration
vllm_base_path = project_root / "vllm/server_benchmarks/results/Qwen2.5-7B-Instruct"
if not vllm_base_path.exists():
    print(f"Error: vLLM results directory not found: {vllm_base_path}")
    sys.exit(1)

vllm_results = {}

# Read all vLLM results
for config_dir in Path(vllm_base_path).iterdir():
    if config_dir.is_dir():
        default_file = config_dir / "default_server.json"
        if default_file.exists():
            with open(default_file, "r") as f:
                data = json.load(f)
                metadata = data["metadata"]
                key = (metadata["content_length"], metadata["concurrency"])
                vllm_results[key] = data["results"][0]

# Compare results
print("=" * 120)
print(
    f"{'Config':<20} {'Metric':<15} {'TensorRT-LLM':<20} {'vLLM':<20} {'Difference':<20} {'% Change':<15}"
)
print("=" * 120)

for result in trtllm_data["results"]:
    config = result["config"]
    prompt_len = config["prompt_len"]
    max_tokens = config["max_tokens"]
    concurrency = config["concurrency"]

    # Find matching vLLM result
    key = (prompt_len, concurrency)
    if key not in vllm_results:
        continue

    vllm_result = vllm_results[key]

    config_str = f"I{prompt_len}_M{max_tokens}_C{concurrency}"

    # Compare TTFT (Time to First Token)
    trtllm_ttft = result["avg_ttft"]
    vllm_ttft = vllm_result["time_to_first_token"]
    ttft_diff = trtllm_ttft - vllm_ttft
    ttft_pct = ((trtllm_ttft - vllm_ttft) / vllm_ttft) * 100

    print(
        f"{config_str:<20} {'TTFT (s)':<15} {trtllm_ttft:<20.6f} {vllm_ttft:<20.6f} {ttft_diff:<20.6f} {ttft_pct:<15.2f}%"
    )

    # Compare Average Latency
    trtllm_lat = result["avg_latency"]
    vllm_lat = vllm_result["avg_latency"]
    lat_diff = trtllm_lat - vllm_lat
    lat_pct = ((trtllm_lat - vllm_lat) / vllm_lat) * 100

    print(
        f"{config_str:<20} {'Avg Latency (s)':<15} {trtllm_lat:<20.6f} {vllm_lat:<20.6f} {lat_diff:<20.6f} {lat_pct:<15.2f}%"
    )

    # Compare Throughput
    trtllm_tput = result["throughput"]
    vllm_tput = vllm_result["throughput"]
    tput_diff = trtllm_tput - vllm_tput
    tput_pct = ((trtllm_tput - vllm_tput) / vllm_tput) * 100

    print(
        f"{config_str:<20} {'Throughput':<15} {trtllm_tput:<20.2f} {vllm_tput:<20.2f} {tput_diff:<20.2f} {tput_pct:<15.2f}%"
    )
    print("-" * 120)

print("\n" + "=" * 120)
print("Summary Statistics")
print("=" * 120)

# Calculate overall statistics
ttft_improvements = []
latency_improvements = []
throughput_improvements = []

for result in trtllm_data["results"]:
    config = result["config"]
    key = (config["prompt_len"], config["concurrency"])
    if key not in vllm_results:
        continue

    vllm_result = vllm_results[key]

    ttft_pct = (
        (result["avg_ttft"] - vllm_result["time_to_first_token"])
        / vllm_result["time_to_first_token"]
    ) * 100
    lat_pct = (
        (result["avg_latency"] - vllm_result["avg_latency"])
        / vllm_result["avg_latency"]
    ) * 100
    tput_pct = (
        (result["throughput"] - vllm_result["throughput"]) / vllm_result["throughput"]
    ) * 100

    ttft_improvements.append(ttft_pct)
    latency_improvements.append(lat_pct)
    throughput_improvements.append(tput_pct)

print(f"\nAverage TTFT Change: {sum(ttft_improvements) / len(ttft_improvements):.2f}%")
print(
    f"  - TensorRT-LLM is {'faster' if sum(ttft_improvements) / len(ttft_improvements) < 0 else 'slower'} on TTFT"
)
print(
    f"\nAverage Latency Change: {sum(latency_improvements) / len(latency_improvements):.2f}%"
)
print(
    f"  - TensorRT-LLM has {'lower' if sum(latency_improvements) / len(latency_improvements) < 0 else 'higher'} latency"
)
print(
    f"\nAverage Throughput Change: {sum(throughput_improvements) / len(throughput_improvements):.2f}%"
)
print(
    f"  - TensorRT-LLM has {'higher' if sum(throughput_improvements) / len(throughput_improvements) > 0 else 'lower'} throughput"
)
print("=" * 120)
