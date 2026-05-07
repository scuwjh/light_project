#!/usr/bin/env python3
"""
vLLM max_num_batched_tokens Benchmark Script (Server-based)

This script systematically tests different max_num_batched_tokens values to understand
their impact on inference metrics (latency, throughput, time-to-first-token, etc.)

max_num_batched_tokens controls the maximum number of tokens in a batch during prefill.
- Higher values allow larger batches but may cause OOM errors
- Lower values are more conservative but may limit throughput

Usage:
    python max_num_batched_tokens_server.py --model MODEL_NAME --content-length 256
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

    max_num_seqs: int
    max_num_batched_tokens: int
    content_length: int = 0
    concurrency: int = 0

    def to_dict(self):
        return {
            "max_num_batched_tokens": self.max_num_batched_tokens,
            "max_num_seqs": self.max_num_seqs,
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


# Baseline configuration
baseline = {
    "max_num_seqs": 16,
}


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
        max_num_seqs=config.max_num_seqs,
        max_num_batched_tokens=config.max_num_batched_tokens,
    ) as server:
        for content_length in content_lengths:
            for concurrency in concurrency_levels:
                combo_count += 1
                config.content_length = content_length
                config.concurrency = concurrency

                print(
                    f"\n[{combo_count}/{total_combos}] max_num_batched_tokens={config.max_num_batched_tokens}"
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
                            max_num_seqs=config.max_num_seqs,
                            max_num_batched_tokens=config.max_num_batched_tokens,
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
                            max_num_seqs=config.max_num_seqs,
                            max_num_batched_tokens=config.max_num_batched_tokens,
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
                output_file = os.path.join(subdir, "max_num_batched_tokens_server.json")

                # Load existing results if file exists
                existing_results = []
                if os.path.exists(output_file):
                    try:
                        with open(output_file, "r") as f:
                            data = json.load(f)
                            existing_results = data.get("results", [])
                    except Exception:
                        pass

                # Add new result if not already present (by max_num_batched_tokens)
                existing_max_tokens = [
                    r.get("config", {}).get("max_num_batched_tokens")
                    for r in existing_results
                ]
                if config.max_num_batched_tokens not in existing_max_tokens:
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
    max_tokens_list = [32, 128, 512, 2048, 8192]

    # Sweep max_num_batched_tokens (affects prefill batching)
    for max_tokens in max_tokens_list:
        configs.append(
            BenchmarkConfig(
                max_num_batched_tokens=max_tokens,
                max_num_seqs=baseline["max_num_seqs"],
            )
        )
    return configs


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark vLLM max_num_batched_tokens using server API"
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
            f"Starting server for config {i + 1}/{len(configs)}: max_num_batched_tokens={config.max_num_batched_tokens}"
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
        print(f"   max_num_batched_tokens: {result.config.max_num_batched_tokens}")
        print(f"   Token Throughput (tokens/sec): {result.throughput:.2f}")
        print(f"   Request Throughput (req/sec): {result.request_throughput:.2f}")
        print(f"   Avg latency: {result.avg_latency:.4f}s")
        print(f"   P99 latency: {result.p99_latency:.4f}s")

    print("\n" + "=" * 80)
    print(
        "Results saved to subdirectories (e.g., C32_Conc1/max_num_batched_tokens_server.json)"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()
