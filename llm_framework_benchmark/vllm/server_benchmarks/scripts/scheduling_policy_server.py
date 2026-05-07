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
from typing import List

import numpy

from .base_server_benchmark import ServerManager, run_concurrent_requests


@dataclass
class BenchmarkConfig:
    """Configuration for a single benchmark run"""

    scheduling_policy: str
    content_length: int = 0
    concurrency: int = 0

    def to_dict(self):
        return {
            "scheduling_policy": self.scheduling_policy,
            "content_length": self.content_length,
            "concurrency": self.concurrency,
        }


@dataclass
class BenchmarkResult:
    """Results from a single benchmark run"""

    config: BenchmarkConfig
    avg_latency: float
    p50_latency: float
    p90_latency: float
    p99_latency: float
    throughput: float  # tokens per second
    request_throughput: float = 0.0  # requests per second
    time_to_first_token: float = 0.0  # TTFT
    error: str = None

    def to_dict(self):
        result = {
            "config": self.config.to_dict(),
            "avg_latency": self.avg_latency,
            "p50_latency": self.p50_latency,
            "p90_latency": self.p90_latency,
            "p99_latency": self.p99_latency,
            "throughput": self.throughput,
            "request_throughput": self.request_throughput,
            "time_to_first_token": self.time_to_first_token,
        }
        if self.error:
            result["error"] = self.error
        return result


def run_benchmark(
    model: str,
    config: BenchmarkConfig,
    content_lengths: List[int],
    concurrency_levels: List[int],
    num_iters: int,
    num_warmup: int,
    port: int,
    output_dir: str,
) -> List[BenchmarkResult]:
    """
    Run benchmark for all content_length and concurrency combinations.
    Server is started once, then loops through content_length and concurrency internally.
    """
    results = []
    total_combos = len(content_lengths) * len(concurrency_levels)
    combo_count = 0

    # Start server once for this config
    with ServerManager(
        model=model,
        port=port,
        scheduling_policy=config.scheduling_policy,
    ) as server:
        for content_length in content_lengths:
            for concurrency in concurrency_levels:
                combo_count += 1
                config.content_length = content_length
                config.concurrency = concurrency

                print(
                    f"\n[{combo_count}/{total_combos}] scheduling_policy={config.scheduling_policy}"
                )
                print(
                    f"  Content length: {content_length} | Concurrency: {concurrency}"
                )

                # Create output subdirectory
                subdir = os.path.join(
                    output_dir, f"I{content_length}_M{content_length}_C{concurrency}"
                )
                os.makedirs(subdir, exist_ok=True)

                try:
                    all_latencies = []
                    all_ttfts = []
                    all_output_tokens = []
                    all_wall_times = []

                    # Warmup
                    print(f"  Running {num_warmup} warmup iterations...")
                    for _ in range(num_warmup):
                        try:
                            asyncio.run(
                                run_concurrent_requests(
                                    server.base_url,
                                    model,
                                    content_length,
                                    concurrency,
                                )
                            )
                        except Exception as e:
                            print(f"    Warmup iteration failed: {e}")
                            continue

                    # Benchmark
                    print(f"  Running {num_iters} benchmark iterations...")
                    import time

                    time.sleep(1)  # brief pause before starting benchmark iterations
                    for i in range(num_iters):
                        try:
                            latencies, ttfts, output_tokens, wall_time = asyncio.run(
                                run_concurrent_requests(
                                    server.base_url,
                                    model,
                                    content_length,
                                    concurrency,
                                    seed=i,
                                )
                            )
                            all_latencies.extend(latencies)
                            all_ttfts.extend(ttfts)
                            all_output_tokens.extend(output_tokens)
                            all_wall_times.append(wall_time)
                        except Exception as e:
                            print(f"    Benchmark iteration failed: {e}")
                            continue

                    latencies_array = numpy.array(all_latencies)

                    # Filter out None values from ttfts before creating array
                    valid_ttfts = [ttft for ttft in all_ttfts if ttft is not None]
                    ttfts_array = (
                        numpy.array(valid_ttfts) if valid_ttfts else numpy.array([])
                    )

                    # Calculate metrics
                    avg_latency = float(numpy.mean(latencies_array))
                    p50_latency = float(numpy.percentile(latencies_array, 50))
                    p90_latency = float(numpy.percentile(latencies_array, 90))
                    p99_latency = float(numpy.percentile(latencies_array, 99))

                    # Throughput: total tokens / total time
                    total_tokens = sum(all_output_tokens) if all_output_tokens else 0
                    total_wall_time = sum(all_wall_times) if all_wall_times else 0
                    total_requests = len(all_latencies)
                    throughput = (
                        total_tokens / total_wall_time if total_wall_time > 0 else 0.0
                    )
                    request_throughput = (
                        total_requests / total_wall_time if total_wall_time > 0 else 0.0
                    )

                    # TTFT: average across all valid requests (where ttft was captured)
                    time_to_first_token = (
                        float(numpy.mean(ttfts_array)) if len(ttfts_array) > 0 else 0.0
                    )

                    result = BenchmarkResult(
                        config=BenchmarkConfig(
                            scheduling_policy=config.scheduling_policy,
                            content_length=content_length,
                            concurrency=concurrency,
                        ),
                        avg_latency=avg_latency,
                        p50_latency=p50_latency,
                        p90_latency=p90_latency,
                        p99_latency=p99_latency,
                        throughput=throughput,
                        request_throughput=request_throughput,
                        time_to_first_token=time_to_first_token,
                    )

                    print(f"  Avg latency: {avg_latency:.4f}s")
                    print(f"  Token Throughput (tokens/sec): {throughput:.4f}")
                    print(f"  Request Throughput (req/sec): {request_throughput:.4f}")
                    print(f"  TTFT: {time_to_first_token:.4f}s")

                except Exception as e:
                    result = BenchmarkResult(
                        config=BenchmarkConfig(
                            scheduling_policy=config.scheduling_policy,
                            content_length=content_length,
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
                    r.get("config", {}).get("scheduling_policy")
                    for r in existing_results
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
                                "content_length": content_length,
                                "concurrency": concurrency,
                                "num_iters": num_iters,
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
        "--port",
        type=int,
        default=8000,
        help="Port for vLLM server",
    )
    parser.add_argument(
        "--content-length",
        type=str,
        default="32,64,128,256,512,1024",
        help="Comma-separated content lengths in tokens",
    )
    parser.add_argument(
        "--num-iters",
        type=int,
        default=10,
        help="Number of iterations per configuration",
    )
    parser.add_argument(
        "--num-warmup", type=int, default=3, help="Number of warmup iterations"
    )
    parser.add_argument(
        "--output-dir", type=str, default="./results", help="Directory to save results"
    )
    parser.add_argument(
        "--concurrency",
        type=str,
        default="1,4,8,16,32,64",
        help="Comma-separated concurrency levels",
    )

    args = parser.parse_args()

    # Parse content lengths and concurrency levels from comma-separated strings
    content_lengths = [int(x) for x in args.content_length.split(",")]
    concurrency_levels = [int(x) for x in args.concurrency.split(",")]

    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)

    # Generate configurations to test
    configs = generate_configs()

    print(f"Testing {len(configs)} different configurations...")
    print(f"Model: {args.model}")
    print(f"Content lengths: {content_lengths}")
    print(f"Concurrency levels: {concurrency_levels}")
    print(f"Iterations per config: {args.num_iters}")
    print()

    # Run benchmarks - each config restarts server, content_length/concurrency loops inside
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
            content_lengths=content_lengths,
            concurrency_levels=concurrency_levels,
            num_iters=args.num_iters,
            num_warmup=args.num_warmup,
            port=args.port,
            output_dir=args.output_dir,
        )
        all_results.extend(results)

    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY: Top 5 configurations by throughput")
    print("=" * 80)

    valid_results = [r for r in all_results if not r.error]
    valid_results.sort(key=lambda x: x.throughput, reverse=True)

    for i, result in enumerate(valid_results[:5], 1):
        print(
            f"\n{i}. Content length: {result.config.content_length} | Concurrency: {result.config.concurrency}"
        )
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
