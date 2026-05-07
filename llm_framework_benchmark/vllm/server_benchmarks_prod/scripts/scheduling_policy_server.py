#!/usr/bin/env python3
"""
vLLM Scheduling Policy Benchmark Script (Server-based)

This script tests different scheduling policies to understand their impact
on inference metrics (latency, throughput, fairness)

Scheduling Policies:
- fcfs (First Come First Served): Requests handled in order of arrival
- priority: Requests handled based on priority (lower value = earlier handling)

Priority scheduling is useful when:
- Different requests have different importance levels
- You want to ensure low-latency for critical requests
- Testing multi-tenant scenarios

Usage:
    python scheduling_policy_server.py --model MODEL_NAME --content-length 256
"""

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from typing import List, Optional

from .base_server_benchmark import (
    BenchmarkResult,
    ServerManager,
    compute_benchmark_stats,
    generate_grouped_prompts,
    run_grouped_requests,
)


@dataclass
class BenchmarkConfig:
    """Configuration for a single benchmark run"""

    scheduling_policy: str
    concurrency: int = 0

    def to_dict(self):
        return {
            "scheduling_policy": self.scheduling_policy,
            "concurrency": self.concurrency,
        }


def run_benchmark(
    model: str,
    config: BenchmarkConfig,
    concurrency_levels: List[int],
    num_iters: int,
    port: int,
    output_dir: str,
    prompts_dir,
    max_model_len: Optional[int] = None,
) -> List[BenchmarkResult]:
    """
    Run benchmark for all concurrency levels.\n    Server is started once, then loops through concurrency internally.
    """
    results = []
    total_combos = len(concurrency_levels)
    combo_count = 0

    # Start server once for this config
    with ServerManager(
        model=model,
        port=port,
        scheduling_policy=config.scheduling_policy,
        max_model_len=max_model_len,
    ) as server:
        for concurrency in concurrency_levels:
            combo_count += 1
            config.concurrency = concurrency

            print(
                f"\n[{combo_count}/{total_combos}] scheduling_policy={config.scheduling_policy}"
            )
            print(f"  Concurrency: {concurrency}")

            # Create output subdirectory
            subdir = os.path.join(output_dir, f"C{concurrency}")
            os.makedirs(subdir, exist_ok=True)

            try:
                # Generate prompts: num_iters = rounds * concurrency
                num_rounds = num_iters // concurrency
                prompt_groups = generate_grouped_prompts(
                    num_rounds, prompts_dir, group_size=concurrency
                )

                # Benchmark
                print(
                    f"  Running benchmark ({num_rounds} rounds x {concurrency} concurrency = {num_rounds * concurrency} iters)..."
                )
                latencies, ttfts, output_tokens, flexible_output_tokens, prompt_tokens, wall_time, gpu_stats = (
                    asyncio.run(
                        run_grouped_requests(server.base_url, model, prompt_groups)
                    )
                )

                stats = compute_benchmark_stats(
                    latencies,
                    ttfts,
                    output_tokens,
                    flexible_output_tokens,
                    prompt_tokens,
                    [wall_time],
                    gpu_stats,
                )
                avg_latency = stats["avg_latency"]
                throughput = stats["throughput"]
                request_throughput = stats["request_throughput"]
                time_to_first_token = stats["time_to_first_token"]

                result = BenchmarkResult(
                    config=BenchmarkConfig(
                        scheduling_policy=config.scheduling_policy,
                        concurrency=concurrency,
                    ),
                    **stats,
                )

                print(f"  Avg latency: {avg_latency:.4f}s")
                print(f"  Token Throughput (tokens/sec): {throughput:.4f}")
                print(f"  Request Throughput (req/sec): {request_throughput:.4f}")
                print(f"  TTFT: {time_to_first_token:.4f}s")
                if gpu_stats:
                    print(
                        f"  GPU Util avg/max: {gpu_stats.get('gpu_util_avg', 0):.1f}% / {gpu_stats.get('gpu_util_max', 0):.1f}%"
                    )
                    print(
                        f"  GPU Mem avg/max: {gpu_stats.get('mem_used_avg_mb', 0):.0f}MB / {gpu_stats.get('mem_used_max_mb', 0):.0f}MB (total: {gpu_stats.get('mem_total_mb', 0):.0f}MB)"
                    )

            except Exception as e:
                result = BenchmarkResult(
                    config=BenchmarkConfig(
                        scheduling_policy=config.scheduling_policy,
                        concurrency=concurrency,
                    ),
                    avg_latency=0.0,
                    p50_latency=0.0,
                    p90_latency=0.0,
                    p99_latency=0.0,
                    throughput=0.0,
                    time_to_first_token=0.0,
                    error=str(e),
                )
                print(f"  ERROR: {e}")

            results.append(result)

            # Save results for this combination (append to subdirectory)
            output_file = os.path.join(subdir, "scheduling_policy_server.json")

            # Load existing results if file exists
            existing_results = []
            if os.path.exists(output_file):
                try:
                    with open(output_file, "r") as f:
                        data = json.load(f)
                        existing_results = data.get("results", [])
                except Exception:
                    pass

            # Add new result if not already present (by scheduling_policy)
            existing_policies = [
                r.get("config", {}).get("scheduling_policy") for r in existing_results
            ]
            if config.scheduling_policy not in existing_policies:
                existing_results.append(result.to_dict())

            # Save combined results
            with open(output_file, "w") as f:
                json.dump(
                    {
                        "metadata": {
                            "model": model,
                            "port": port,
                            "num_iters": num_iters,
                            "concurrency": concurrency,
                        },
                        "results": existing_results,
                    },
                    f,
                    indent=2,
                )

    return results


def generate_configs() -> List[BenchmarkConfig]:
    """Generate a list of configurations to test"""

    configs = []
    # Test different scheduling policies
    scheduling_policies = ["fcfs", "priority"]

    for policy in scheduling_policies:
        configs.append(
            BenchmarkConfig(
                scheduling_policy=policy,
            )
        )
    return configs


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark vLLM scheduling policy using server API"
    )
    parser.add_argument("--model", type=str, required=True, help="Model name or path")
    parser.add_argument(
        "--prompts-dir",
        type=str,
        required=True,
        help="Directory containing .chatml or .txt prompt files (default: ./prompts)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for vLLM server",
    )
    parser.add_argument(
        "--output-dir", type=str, default="./results", help="Directory to save results"
    )
    parser.add_argument(
        "--concurrency",
        type=str,
        default="16,32",
        help="Comma-separated concurrency levels",
    )
    parser.add_argument(
        "--num-iters",
        type=int,
        default=1280,
        help="Number of iterations per configuration",
    )
    parser.add_argument(
        "--max-model-len",
        type=int,
        default=None,
        help="Maximum model sequence length (overrides model default)",
    )

    args = parser.parse_args()

    prompts_dir = args.prompts_dir
    # Parse content lengths and concurrency levels from comma-separated strings
    concurrency_levels = [int(x) for x in args.concurrency.split(",")]

    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)

    # Generate configurations to test
    configs = generate_configs()

    print(f"Testing {len(configs)} different configurations...")
    print(f"Model: {args.model}")

    print(f"Concurrency levels: {concurrency_levels}")
    print(f"Iterations per config: {args.num_iters}")
    print()

    # Run benchmarks - each config restarts server, concurrency loops inside
    all_results = []
    for i, config in enumerate(configs):
        print(f"\n{'=' * 60}")
        print(
            f"Starting server for config {i + 1}/{len(configs)}: scheduling_policy={config.scheduling_policy}"
        )
        print(f"{'=' * 60}")

        results = run_benchmark(
            model=args.model,
            config=config,
            concurrency_levels=concurrency_levels,
            num_iters=args.num_iters,
            port=args.port,
            output_dir=args.output_dir,
            prompts_dir=prompts_dir,
            max_model_len=args.max_model_len,
        )
        all_results.extend(results)

    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY: Top 5 configurations by throughput")
    print("=" * 80)

    valid_results = [r for r in all_results if not r.error]
    valid_results.sort(key=lambda x: x.throughput, reverse=True)

    for i, result in enumerate(valid_results[:5], 1):
        print(f"\n{i}. Concurrency: {result.config.concurrency}")
        print(f"   scheduling_policy: {result.config.scheduling_policy}")
        print(f"   Token Throughput (tokens/sec): {result.throughput:.2f}")
        print(f"   Request Throughput (req/sec): {result.request_throughput:.2f}")
        print(f"   Avg latency: {result.avg_latency:.4f}s")
        print(f"   P99 latency: {result.p99_latency:.4f}s")

    # Compare scheduling policies
    print("\n" + "=" * 80)
    print("Scheduling Policy Comparison")
    print("=" * 80)

    fcfs_results = [
        r for r in all_results if r.config.scheduling_policy == "fcfs" and not r.error
    ]
    priority_results = [
        r
        for r in all_results
        if r.config.scheduling_policy == "priority" and not r.error
    ]

    if fcfs_results and priority_results:
        fcfs_avg_tp = sum(r.throughput for r in fcfs_results) / len(fcfs_results)
        priority_avg_tp = sum(r.throughput for r in priority_results) / len(
            priority_results
        )
        fcfs_avg_lat = sum(r.avg_latency for r in fcfs_results) / len(fcfs_results)
        priority_avg_lat = sum(r.avg_latency for r in priority_results) / len(
            priority_results
        )

        print("\nFCFS policy:")
        print(f"  Avg throughput: {fcfs_avg_tp:.2f} tokens/s")
        print(f"  Avg latency: {fcfs_avg_lat:.4f}s")

        print("\nPriority policy:")
        print(f"  Avg throughput: {priority_avg_tp:.2f} tokens/s")
        print(f"  Avg latency: {priority_avg_lat:.4f}s")

        tp_diff = ((fcfs_avg_tp - priority_avg_tp) / priority_avg_tp) * 100
        lat_diff = ((fcfs_avg_lat - priority_avg_lat) / priority_avg_lat) * 100

        if tp_diff > 0:
            print(f"\nFCFS is {abs(tp_diff):.1f}% higher throughput than priority")
        else:
            print(f"\nPriority is {abs(tp_diff):.1f}% higher throughput than FCFS")

        if lat_diff > 0:
            print(f"FCFS has {abs(lat_diff):.1f}% higher latency than priority")
        else:
            print(f"Priority has {abs(lat_diff):.1f}% higher latency than FCFS")

    print("\n" + "=" * 80)
    print(
        "Results saved to subdirectories (e.g., C32_Conc1/scheduling_policy_server.json)"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()
