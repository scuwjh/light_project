#!/usr/bin/env python3
"""
TensorRT-LLM KV Cache Configuration Benchmark Script

Server must already be running with the specified kv-cache-fraction.

Usage:
    python -m scripts.kv_cache_config_server --host localhost --port 8000 \
        --model MODEL_NAME --prompts-dir ./prompts/data.jsonl --kv-cache-fraction 0.9
"""

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from typing import List

from .base_server_benchmark import (
    BenchmarkResult,
    compute_benchmark_stats,
    generate_grouped_prompts,
    run_grouped_requests,
)


@dataclass
class BenchmarkConfig:
    kv_cache_fraction: float
    concurrency: int = 0

    def to_dict(self):
        return {
            "kv_cache_fraction": self.kv_cache_fraction,
            "concurrency": self.concurrency,
        }


def run_benchmark(
    host: str,
    port: int,
    model: str,
    kv_cache_fraction: float,
    concurrency_levels: List[int],
    num_iters: int,
    prompts_dir: str,
    output_dir: str,
) -> List[BenchmarkResult]:
    """Run benchmark for all concurrency levels. Server must already be running."""
    results = []
    base_url = f"http://{host}:{port}"

    for combo_count, concurrency in enumerate(concurrency_levels, 1):
        print(
            f"\n[{combo_count}/{len(concurrency_levels)}] kv_cache_fraction={kv_cache_fraction}"
        )
        print(f"  Concurrency: {concurrency}")

        subdir = os.path.join(output_dir, f"C{concurrency}")
        os.makedirs(subdir, exist_ok=True)

        try:
            num_rounds = num_iters // concurrency
            prompt_groups = generate_grouped_prompts(
                num_rounds, prompts_dir, group_size=concurrency
            )

            print(
                f"  Running benchmark ({num_rounds} rounds x {concurrency} concurrency = {num_rounds * concurrency} iters)..."
            )
            latencies, ttfts, output_tokens, flexible_output_tokens, prompt_tokens, wall_time, gpu_stats = asyncio.run(
                run_grouped_requests(base_url, model, prompt_groups)
            )

            stats = compute_benchmark_stats(
                latencies, ttfts, output_tokens, flexible_output_tokens,
                prompt_tokens, [wall_time], gpu_stats,
            )

            result = BenchmarkResult(
                config=BenchmarkConfig(
                    kv_cache_fraction=kv_cache_fraction, concurrency=concurrency
                ),
                **stats,
            )

            print(f"  Avg latency: {result.avg_latency:.4f}s")
            print(f"  Token Throughput (tokens/sec): {result.throughput:.4f}")
            print(f"  Request Throughput (req/sec): {result.request_throughput:.4f}")
            print(f"  TTFT: {result.time_to_first_token:.4f}s")
            if gpu_stats:
                print(f"  GPU Util avg/max: {gpu_stats.get('gpu_util_avg', 0):.1f}% / {gpu_stats.get('gpu_util_max', 0):.1f}%")
                print(f"  GPU Mem avg/max: {gpu_stats.get('mem_used_avg_mb', 0):.0f}MB / {gpu_stats.get('mem_used_max_mb', 0):.0f}MB (total: {gpu_stats.get('mem_total_mb', 0):.0f}MB)")

        except Exception as e:
            result = BenchmarkResult(
                config=BenchmarkConfig(
                    kv_cache_fraction=kv_cache_fraction, concurrency=concurrency
                ),
                avg_latency=0.0,
                p50_latency=0.0,
                p90_latency=0.0,
                p99_latency=0.0,
                throughput=0.0,
                error=str(e),
            )
            print(f"  ERROR: {e}")

        results.append(result)

        output_file = os.path.join(subdir, "kv_cache_config_server.json")
        existing_results = []
        if os.path.exists(output_file):
            try:
                with open(output_file, "r") as f:
                    existing_results = json.load(f).get("results", [])
            except Exception:
                pass

        existing_keys = [
            r.get("config", {}).get("kv_cache_fraction") for r in existing_results
        ]
        if kv_cache_fraction not in existing_keys:
            existing_results.append(result.to_dict())

        with open(output_file, "w") as f:
            json.dump(
                {
                    "metadata": {
                        "host": host,
                        "port": port,
                        "model": model,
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
        "--prompts-dir", type=str, required=True, help="Path to JSONL prompts file"
    )
    parser.add_argument(
        "--kv-cache-fraction",
        type=float,
        required=True,
        help="KV cache free GPU memory fraction (must match server)",
    )
    parser.add_argument("--concurrency", type=str, default="1,4,8,16,32,64")
    parser.add_argument("--num-iters", type=int, default=1280)
    parser.add_argument("--output-dir", type=str, default="./results")

    args = parser.parse_args()
    concurrency_levels = [int(x) for x in args.concurrency.split(",")]
    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 80)
    print(
        f"TensorRT-LLM KV Cache Config Benchmark (kv_cache_fraction={args.kv_cache_fraction})"
    )
    print("=" * 80)
    print(f"Server: {args.host}:{args.port}")
    print(f"Model: {args.model}")
    print(f"Prompts: {args.prompts_dir}")
    print(f"Concurrency levels: {concurrency_levels}")
    print()

    results = run_benchmark(
        host=args.host,
        port=args.port,
        model=args.model,
        kv_cache_fraction=args.kv_cache_fraction,
        concurrency_levels=concurrency_levels,
        num_iters=args.num_iters,
        prompts_dir=args.prompts_dir,
        output_dir=args.output_dir,
    )

    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    for i, r in enumerate([r for r in results if not r.error], 1):
        print(
            f"\n{i}. Concurrency: {r.config.concurrency}, kv_cache_fraction: {r.config.kv_cache_fraction}"
        )
        print(
            f"   Token Throughput: {r.throughput:.2f} tokens/s, Avg latency: {r.avg_latency:.4f}s"
        )


if __name__ == "__main__":
    main()
