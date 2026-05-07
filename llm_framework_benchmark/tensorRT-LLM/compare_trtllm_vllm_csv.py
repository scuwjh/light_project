#!/usr/bin/env python3
"""
Compare TensorRT-LLM and vLLM benchmark results for Qwen2.5-7B-Instruct
Output to CSV file
"""
import json
import csv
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

with open(trtllm_file, 'r') as f:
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
            with open(default_file, 'r') as f:
                data = json.load(f)
                metadata = data['metadata']
                key = (metadata['content_length'], metadata['concurrency'])
                vllm_results[key] = data['results'][0]

# Prepare CSV data
csv_data = []

for result in trtllm_data['results']:
    config = result['config']
    prompt_len = config['prompt_len']
    max_tokens = config['max_tokens']
    concurrency = config['concurrency']

    # Find matching vLLM result
    key = (prompt_len, concurrency)
    if key not in vllm_results:
        continue

    vllm_result = vllm_results[key]

    # TTFT comparison
    trtllm_ttft = result['avg_ttft']
    vllm_ttft = vllm_result['time_to_first_token']
    ttft_diff = trtllm_ttft - vllm_ttft
    ttft_pct = ((trtllm_ttft - vllm_ttft) / vllm_ttft) * 100

    # Latency comparison
    trtllm_lat = result['avg_latency']
    vllm_lat = vllm_result['avg_latency']
    lat_diff = trtllm_lat - vllm_lat
    lat_pct = ((trtllm_lat - vllm_lat) / vllm_lat) * 100

    # Throughput comparison
    trtllm_tput = result['throughput']
    vllm_tput = vllm_result['throughput']
    tput_diff = trtllm_tput - vllm_tput
    tput_pct = ((trtllm_tput - vllm_tput) / vllm_tput) * 100

    csv_data.append({
        'Prompt_Length': prompt_len,
        'Max_Tokens': max_tokens,
        'Concurrency': concurrency,
        'TensorRT_TTFT': trtllm_ttft,
        'vLLM_TTFT': vllm_ttft,
        'TTFT_Diff': ttft_diff,
        'TTFT_Pct_Change': f"{ttft_pct:.2f}%",
        'TensorRT_Latency': trtllm_lat,
        'vLLM_Latency': vllm_lat,
        'Latency_Diff': lat_diff,
        'Latency_Pct_Change': f"{lat_pct:.2f}%",
        'TensorRT_Throughput': trtllm_tput,
        'vLLM_Throughput': vllm_tput,
        'Throughput_Diff': tput_diff,
        'Throughput_Pct_Change': f"{tput_pct:.2f}%",
    })

# Write to CSV
output_file = project_root / "trtllm_vs_vllm_comparison.csv"
with open(output_file, 'w', newline='') as csvfile:
    fieldnames = [
        'Prompt_Length', 'Max_Tokens', 'Concurrency',
        'TensorRT_TTFT', 'vLLM_TTFT', 'TTFT_Diff', 'TTFT_Pct_Change',
        'TensorRT_Latency', 'vLLM_Latency', 'Latency_Diff', 'Latency_Pct_Change',
        'TensorRT_Throughput', 'vLLM_Throughput', 'Throughput_Diff', 'Throughput_Pct_Change'
    ]
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

    writer.writeheader()
    for row in csv_data:
        writer.writerow(row)

print(f"Comparison results saved to: {output_file}")
print(f"Total configurations compared: {len(csv_data)}")

# Calculate and save summary statistics
summary_data = []
ttft_improvements = [row['TTFT_Pct_Change'] for row in csv_data]
latency_improvements = [row['Latency_Pct_Change'] for row in csv_data]
throughput_improvements = [row['Throughput_Pct_Change'] for row in csv_data]

# Convert percentage strings back to floats for calculation
ttft_values = [float(x.rstrip('%')) for x in ttft_improvements]
latency_values = [float(x.rstrip('%')) for x in latency_improvements]
throughput_values = [float(x.rstrip('%')) for x in throughput_improvements]

summary_data.append({
    'Metric': 'TTFT',
    'Avg_Pct_Change': f"{sum(ttft_values) / len(ttft_values):.2f}%",
    'Min_Pct_Change': f"{min(ttft_values):.2f}%",
    'Max_Pct_Change': f"{max(ttft_values):.2f}%",
    'TensorRT_Better': 'Yes' if sum(ttft_values) / len(ttft_values) < 0 else 'No'
})

summary_data.append({
    'Metric': 'Latency',
    'Avg_Pct_Change': f"{sum(latency_values) / len(latency_values):.2f}%",
    'Min_Pct_Change': f"{min(latency_values):.2f}%",
    'Max_Pct_Change': f"{max(latency_values):.2f}%",
    'TensorRT_Better': 'Yes' if sum(latency_values) / len(latency_values) < 0 else 'No'
})

summary_data.append({
    'Metric': 'Throughput',
    'Avg_Pct_Change': f"{sum(throughput_values) / len(throughput_values):.2f}%",
    'Min_Pct_Change': f"{min(throughput_values):.2f}%",
    'Max_Pct_Change': f"{max(throughput_values):.2f}%",
    'TensorRT_Better': 'Yes' if sum(throughput_values) / len(throughput_values) > 0 else 'No'
})

summary_file = project_root / "trtllm_vs_vllm_summary.csv"
with open(summary_file, 'w', newline='') as csvfile:
    fieldnames = ['Metric', 'Avg_Pct_Change', 'Min_Pct_Change', 'Max_Pct_Change', 'TensorRT_Better']
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

    writer.writeheader()
    for row in summary_data:
        writer.writerow(row)

print(f"Summary statistics saved to: {summary_file}")
