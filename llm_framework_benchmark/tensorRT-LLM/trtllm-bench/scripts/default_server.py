#!/usr/bin/env python3
"""
TensorRT-LLM Default Benchmark Script

This script benchmarks TensorRT-LLM with default settings to establish a baseline
for performance metrics (latency, throughput, time-to-first-token, etc.)

Based on: https://nvidia.github.io/TensorRT-LLM/1.1.0rc5/commands/trtllm-serve/trtllm-serve.html

Usage:
    python default_server.py --host localhost --port 8000 --model MODEL_NAME
"""

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from typing import List

from .base_server_benchmark import (
    calculate_metrics,
    generate_test_prompts,
    run_concurrent_chat_requests,
)


@dataclass
class BenchmarkConfig:
    """Configuration for a single benchmark run"""

    name: str = "default"
    content_length: int = 0
    concurrency: int = 0

    def to_dict(self):
        return {
            "name": self.name,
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
    throughput: float  # tokens per second (for backward compatibility)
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
    host: str,
    port: int,
    model: str,
    config: BenchmarkConfig,
    content_lengths: List[int],
    concurrency_levels: List[int],
    num_iters: int,
    num_warmup: int,
    vocab_size: int,
    output_dir: str,
) -> List[BenchmarkResult]:
    """
    Run benchmark for all content_length and concurrency combinations.
    Assumes TensorRT-LLM server is already running.
    """
    results = []
    base_url = f"http://{host}:{port}"
    total_combos = len(content_lengths) * len(concurrency_levels)
    combo_count = 0

    for content_length in content_lengths:
        for concurrency in concurrency_levels:
            combo_count += 1
            config.content_length = content_length
            config.concurrency = concurrency

            print(f"\n[{combo_count}/{total_combos}] {config.name}")
            print(f"  Content length: {content_length} | Concurrency: {concurrency}")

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
                total_errors = 0

                # Warmup
                print(f"  Running {num_warmup} warmup iterations...")
                for _ in range(num_warmup):
                    try:
                        prompts = generate_test_prompts(
                            concurrency,
                            prompt_len=content_length,
                            vocab_size=vocab_size,
                        )
                        asyncio.run(
                            run_concurrent_chat_requests(
                                base_url, model, prompts, content_length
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
                        prompts = generate_test_prompts(
                            concurrency,
                            prompt_len=content_length,
                            vocab_size=vocab_size,
                            seed=i,
                        )
                        latencies, ttfts, error_count, output_tokens, wall_time = (
                            asyncio.run(
                                run_concurrent_chat_requests(
                                    base_url, model, prompts, content_length
                                )
                            )
                        )
                        all_latencies.extend(latencies)
                        all_ttfts.extend(ttfts)
                        all_output_tokens.extend(output_tokens)
                        all_wall_times.append(wall_time)
                        total_errors += error_count
                    except Exception as e:
                        print(f"    Benchmark iteration failed: {e}")
                        total_errors += concurrency
                        continue

                # Calculate metrics using actual tokens generated and wall-clock time
                total_tokens = sum(all_output_tokens) if all_output_tokens else 0
                total_wall_time = sum(all_wall_times) if all_wall_times else 0
                total_requests = len(all_latencies)
                metrics = calculate_metrics(
                    all_latencies,
                    all_ttfts,
                    total_tokens,
                    total_wall_time,
                    total_requests,
                )

                result = BenchmarkResult(
                    config=BenchmarkConfig(
                        name=config.name,
                        content_length=content_length,
                        concurrency=concurrency,
                    ),
                    avg_latency=metrics["avg_latency"],
                    p50_latency=metrics["p50_latency"],
                    p90_latency=metrics["p90_latency"],
                    p99_latency=metrics["p99_latency"],
                    throughput=metrics["throughput"],
                    request_throughput=metrics["request_throughput"],
                    time_to_first_token=metrics["avg_ttft"],
                )

                print(f"  Avg latency: {result.avg_latency:.4f}s")
                print(
                    f"  Token Throughput (tokens/sec): {metrics['token_throughput']:.4f}"
                )
                print(
                    f"  Request Throughput (req/sec): {metrics['request_throughput']:.4f}"
                )
                print(f"  TTFT: {result.time_to_first_token:.4f}s")
                print(f"  Errors: {total_errors}")

            except Exception as e:
                result = BenchmarkResult(
                    config=BenchmarkConfig(
                        name=config.name,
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

            # Save results for this combination
            output_file = os.path.join(subdir, "default_server.json")

            # Load existing results if file exists
            existing_results = []
            if os.path.exists(output_file):
                try:
                    with open(output_file, "r") as f:
                        data = json.load(f)
                        existing_results = data.get("results", [])
                except Exception:
                    pass

            # Add new result
            existing_results.append(result.to_dict())

            # Save combined results
            with open(output_file, "w") as f:
                json.dump(
                    {
                        "metadata": {
                            "host": host,
                            "port": port,
                            "model": model,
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


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark TensorRT-LLM with default settings"
    )
    parser.add_argument("--host", type=str, default="localhost", help="Server host")
    parser.add_argument("--port", type=int, default=8000, help="Server port")
    parser.add_argument("--model", type=str, required=True, help="Model name")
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
        default="16,32,64",
        help="Comma-separated concurrency levels",
    )
    parser.add_argument(
        "--vocab-size",
        type=int,
        default=10000,
        help="Vocabulary size for random token IDs",
    )

    args = parser.parse_args()

    # Parse content lengths and concurrency levels
    content_lengths = [int(x) for x in args.content_length.split(",")]
    concurrency_levels = [int(x) for x in args.concurrency.split(",")]

    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)

    # Default configuration only
    config = BenchmarkConfig(name="default")

    print("=" * 80)
    print("TensorRT-LLM Default Benchmark")
    print("=" * 80)
    print(f"Server: {args.host}:{args.port}")
    print(f"Model: {args.model}")
    print(f"Content lengths: {content_lengths}")
    print(f"Concurrency levels: {concurrency_levels}")
    print(f"Iterations per config: {args.num_iters}")
    print()

    # Run benchmarks
    results = run_benchmark(
        host=args.host,
        port=args.port,
        model=args.model,
        config=config,
        content_lengths=content_lengths,
        concurrency_levels=concurrency_levels,
        num_iters=args.num_iters,
        num_warmup=args.num_warmup,
        vocab_size=args.vocab_size,
        output_dir=args.output_dir,
    )

    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY: Default Configuration Results")
    print("=" * 80)

    valid_results = [r for r in results if not r.error]

    for i, result in enumerate(valid_results, 1):
        print(
            f"\n{i}. Content length: {result.config.content_length} | Concurrency: {result.config.concurrency}"
        )
        print(f"   Token Throughput (tokens/sec): {result.throughput:.4f}")
        print(f"   Request Throughput (req/sec): {result.request_throughput:.4f}")
        print(f"   Avg latency: {result.avg_latency:.4f}s")
        print(f"   P99 latency: {result.p99_latency:.4f}s")

    print("\n" + "=" * 80)
    print("Results saved to subdirectories")
    print("=" * 80)


if __name__ == "__main__":
    main()
