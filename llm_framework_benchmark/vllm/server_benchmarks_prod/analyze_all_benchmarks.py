import glob
import json
import os
import re
import pandas as pd

BASE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "results", "Qwen2.5-7B-Instruct"
)
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "analysis")
os.makedirs(OUTPUT_DIR, exist_ok=True)

def get_files(pattern):
    return glob.glob(os.path.join(BASE_PATH, "*", pattern))

def parse_dir_info(file_path):
    dir_name = os.path.basename(os.path.dirname(file_path))
    match = re.match(r"I(\d+)_M(\d+)_C(\d+)", dir_name)
    if match:
        return {
            "Input Length": int(match.group(1)),
            "Max Tokens": int(match.group(2)),
            "Concurrency": int(match.group(3)),
        }
    return {"Input Length": None, "Max Tokens": None, "Concurrency": None}

def analyze_benchmark(benchmark_type, config_key, baseline_val=None, is_boolean=False):
    files = get_files(f"{benchmark_type}_server.json")
    if not files:
        print(f"No files found for {benchmark_type}")
        return

    results_data = []
    metrics = [
        "avg_latency",
        "p50_latency",
        "p90_latency",
        "p99_latency",
        "avg_ttft",
        "p50_ttft",
        "p90_ttft",
        "p99_ttft",
        "avg_tpot",
        "p50_tpot",
        "p90_tpot",
        "p99_tpot",
        "avg_itl",
        "p50_itl",
        "p90_itl",
        "p99_itl",
        "throughput_req",
        "throughput_tok",
        "throughput",
        "time_to_first_token",
    ]

    for file in files:
        dir_info = parse_dir_info(file)
        try:
            with open(file, "r") as f:
                data = json.load(f)
        except Exception as e:
            print(f"Error reading {file}: {e}")
            continue

        if "results" not in data:
            continue

        # Group by config value
        config_results = {}
        for res in data["results"]:
            val = res["config"].get(config_key)
            if val is not None:
                # Handle both old and new metric formats
                if "metrics" in res:
                    config_results[val] = res["metrics"]
                else:
                    config_results[val] = res

        if not config_results:
            continue

        # Determine baseline
        if baseline_val is not None and baseline_val in config_results:
            baseline = baseline_val
        else:
            # Use the first sorted key as baseline if not specified or not found
            baseline = sorted(list(config_results.keys()))[0]

        for val, metric_data in config_results.items():
            row = {
                "Input Length": dir_info["Input Length"],
                "Max Tokens": dir_info["Max Tokens"],
                "Concurrency": dir_info["Concurrency"],
                config_key: val,
            }
            
            for metric in metrics:
                if metric in metric_data:
                    row[metric] = metric_data[metric]
                    
                    # Calculate percentage change if not baseline
                    if val != baseline and baseline in config_results and metric in config_results[baseline]:
                        base_val = config_results[baseline][metric]
                        if base_val > 0:
                            pct_change = ((metric_data[metric] - base_val) / base_val) * 100
                            row[f"{metric} % Change"] = pct_change
                        else:
                            row[f"{metric} % Change"] = None
                else:
                    row[metric] = None
                    row[f"{metric} % Change"] = None
                    
            results_data.append(row)

    if results_data:
        df = pd.DataFrame(results_data)
        # Sort by Input Length, Concurrency, and config_key
        df = df.sort_values(by=["Input Length", "Concurrency", config_key])
        
        output_file_name = f"{benchmark_type}_analysis.xlsx"
        output_path = os.path.join(OUTPUT_DIR, output_file_name)
        df.to_excel(output_path, index=False)
        print(f"Analysis for {benchmark_type} saved to {output_path}")

def main():
    # List of all benchmarks to analyze
    # Format: (benchmark_type, config_key, baseline_val)
    benchmarks = [
        # Original benchmarks
        ("chunked_prefill", "chunked_prefill", False),
        ("max_num_seqs", "max_num_seqs", 512),
        ("block_size", "block_size", 16),
        ("dtype", "dtype", "half"),
        ("tensor_parallel_size", "tensor_parallel_size", 1),
        ("gpu_memory_utilization", "gpu_memory_utilization", 0.8),
        ("max_num_batched_tokens", "max_num_batched_tokens", 32),
        ("prefix_caching", "prefix_caching", False),
        
        # Additional benchmarks
        ("cpu_offload_gb", "cpu_offload_gb", 0),
        ("load_format", "load_format", "auto"),
        ("max_model_len", "max_model_len", None),
        ("pipeline_parallel_size", "pipeline_parallel_size", 1),
        ("swap_space", "swap_space", 0),
        ("stream_interval", "stream_interval", 1),
        ("scheduling_policy", "scheduling_policy", "fcfs"),
        ("enforce_eager", "enforce_eager", False),
    ]

    print("Starting analysis of all benchmarks...")
    for b_type, c_key, baseline in benchmarks:
        analyze_benchmark(b_type, c_key, baseline)
    print("All analysis complete!")

if __name__ == "__main__":
    main()
