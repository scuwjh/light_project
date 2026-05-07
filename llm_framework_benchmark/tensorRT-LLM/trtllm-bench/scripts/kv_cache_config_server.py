#!/usr/bin/env python3
"""
TensorRT-LLM KV Cache Configuration Benchmark Script

This script tests different KV cache configurations to understand their impact on
performance. KV cache settings control memory allocation for key-value caching.

Based on: https://nvidia.github.io/TensorRT-LLM/1.1.0rc5/commands/trtllm-serve/trtllm-serve.html
Parameters:
  --kv-cache-free-gpu-mem-fraction: Fraction of free GPU memory for KV cache (default: 0.9)
  --enable-chunked-context: Enable chunked context for longer sequences

Usage:
    python kv_cache_config_server.py --host localhost --port 8000 --model MODEL_NAME --kv-cache-fraction 0.9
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

    kv_cache_fraction: float
    enable_chunked_context: bool = False
    content_length: int = 0
    concurrency: int = 0

    def to_dict(self):
        return {
            "kv_cache_fraction": self.kv_cache_fraction,
            "enable_chunked_context": self.enable_chunked_context,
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
    throughput: float
    request_throughput: float = 0.0  # requests per second
    time_to_first_token: float = 0.0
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
    kv_cache_fraction: float,
    enable_chunked_context: bool,
    content_lengths: List[int],
    concurrency_levels: List[int],
    num_iters: int,
    num_warmup: int,
    vocab_size: int,
    output_dir: str,
) -> List[BenchmarkResult]:
    """
    Run benchmark for all content_length and concurrency combinations.
    """
    results = []
    base_url = f"http://{host}:{port}"
    total_combos = len(content_lengths) * len(concurrency_levels)
    combo_count = 0

    for content_length in content_lengths:
        for concurrency in concurrency_levels:
            combo_count += 1
            config = BenchmarkConfig(
                kv_cache_fraction=kv_cache_fraction,
                enable_chunked_context=enable_chunked_context,
                content_length=content_length,
                concurrency=concurrency,
            )

            print(
                f"\n[{combo_count}/{total_combos}] KV={kv_cache_fraction}, Chunked={enable_chunked_context}"
            )
            print(f"  Content length: {content_length} | Concurrency: {concurrency}")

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

                time.sleep(1)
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
                    config=config,
                    avg_latency=metrics["avg_latency"],
                    p50_latency=metrics["p50_latency"],
                    p90_latency=metrics["p90_latency"],
                    p99_latency=metrics["p99_latency"],
                    throughput=metrics["throughput"],
                    request_throughput=metrics["request_throughput"],
                    time_to_first_token=metrics["avg_ttft"],
                )

                print(
                    f"  Token Throughput (tokens/sec): {metrics['token_throughput']:.4f}"
                )
                print(
                    f"  Request Throughput (req/sec): {metrics['request_throughput']:.4f}"
                )
                print(f"  Avg latency: {result.avg_latency:.4f}s")

            except Exception as e:
                result = BenchmarkResult(
                    config=config,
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

            output_file = os.path.join(subdir, "kv_cache_config_server.json")
            existing_results = []
            if os.path.exists(output_file):
                try:
                    with open(output_file, "r") as f:
                        data = json.load(f)
                        existing_results = data.get("results", [])
                except Exception:
                    pass

            # Check if this config already exists
            config_key = (kv_cache_fraction, enable_chunked_context)
            existing_configs = [
                (
                    r.get("config", {}).get("kv_cache_fraction"),
                    r.get("config", {}).get("enable_chunked_context"),
                )
                for r in existing_results
            ]
            if config_key not in existing_configs:
                existing_results.append(result.to_dict())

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
        description="Benchmark TensorRT-LLM KV cache configuration"
    )
    parser.add_argument("--host", type=str, default="localhost")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--model", type=str, required=True)
    parser.add_argument(
        "--kv-cache-fraction",
        type=float,
        required=True,
        help="KV cache free GPU memory fraction (must match server config)",
    )
    parser.add_argument(
        "--enable-chunked-context",
        action="store_true",
        help="Whether chunked context is enabled (must match server config)",
    )
    parser.add_argument("--content-length", type=str, default="32,64,128,256,512,1024")
    parser.add_argument("--num-iters", type=int, default=10)
    parser.add_argument("--num-warmup", type=int, default=3)
    parser.add_argument("--output-dir", type=str, default="./results")
    parser.add_argument("--concurrency", type=str, default="16,32,64")
    parser.add_argument("--vocab-size", type=int, default=10000)

    args = parser.parse_args()

    content_lengths = [int(x) for x in args.content_length.split(",")]
    concurrency_levels = [int(x) for x in args.concurrency.split(",")]
    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 80)
    print("TensorRT-LLM KV Cache Configuration Benchmark")
    print("=" * 80)
    print(f"Server: {args.host}:{args.port}")
    print(f"Model: {args.model}")
    print(f"KV Cache Fraction: {args.kv_cache_fraction}")
    print(f"Chunked Context: {args.enable_chunked_context}")
    print(f"Content lengths: {content_lengths}")
    print(f"Concurrency levels: {concurrency_levels}")
    print()

    results = run_benchmark(
        host=args.host,
        port=args.port,
        model=args.model,
        kv_cache_fraction=args.kv_cache_fraction,
        enable_chunked_context=args.enable_chunked_context,
        content_lengths=content_lengths,
        concurrency_levels=concurrency_levels,
        num_iters=args.num_iters,
        num_warmup=args.num_warmup,
        vocab_size=args.vocab_size,
        output_dir=args.output_dir,
    )

    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)

    valid_results = [r for r in results if not r.error]
    for result in valid_results:
        print(
            f"KV={result.config.kv_cache_fraction}, "
            f"Chunked={result.config.enable_chunked_context}, "
            f"CL={result.config.content_length}, "
            f"Conc={result.config.concurrency}: "
            f"TPS={result.throughput:.2f}, RPS={result.request_throughput:.2f}"
        )


if __name__ == "__main__":
    main()
