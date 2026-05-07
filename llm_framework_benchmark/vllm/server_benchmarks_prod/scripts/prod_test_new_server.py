#!/usr/bin/env python3
"""
vLLM Prod Test New Benchmark Script (Server-based)

Fixed configuration: --enable-prefix-caching --tensor-parallel-size 2

Usage:
    python prod_test_new_server.py --model MODEL_NAME --prompts-dir DIR
"""

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from typing import List

from .base_server_benchmark import (
    BenchmarkResult,
    ServerManager,
    compute_benchmark_stats,
    generate_grouped_prompts,
    run_grouped_requests,
)

TENSOR_PARALLEL_SIZE = 2
ENABLE_PREFIX_CACHING = True


@dataclass
class BenchmarkConfig:
    name: str = "prod_test_new"
    concurrency: int = 0
    max_model_len: int = None

    def to_dict(self):
        return {
            "name": self.name,
            "concurrency": self.concurrency,
            "max_model_len": self.max_model_len,
            "tensor_parallel_size": TENSOR_PARALLEL_SIZE,
            "enable_prefix_caching": ENABLE_PREFIX_CACHING,
        }


def run_benchmark(
    model: str,
    config: BenchmarkConfig,
    concurrency_levels: List[int],
    num_iters: int,
    port: int,
    output_dir: str,
    prompts_dir,
    max_model_len=None,
) -> List[BenchmarkResult]:
    results = []
    total_combos = len(concurrency_levels)
    combo_count = 0

    with ServerManager(
        model=model,
        port=port,
        max_model_len=max_model_len,
        tensor_parallel_size=TENSOR_PARALLEL_SIZE,
        prefix_caching=ENABLE_PREFIX_CACHING,
    ) as server:
        for concurrency in concurrency_levels:
            combo_count += 1
            config.concurrency = concurrency

            print(f"\n[{combo_count}/{total_combos}] {config.name}")
            print(f"  Concurrency: {concurrency}")
            print(
                f"  max_model_len={config.max_model_len}, tensor_parallel_size={TENSOR_PARALLEL_SIZE}, enable_prefix_caching={ENABLE_PREFIX_CACHING}"
            )

            subdir = os.path.join(output_dir, f"C{concurrency}")
            os.makedirs(subdir, exist_ok=True)

            cfg = BenchmarkConfig(
                name=config.name,
                concurrency=concurrency,
                max_model_len=config.max_model_len,
            )
            try:
                num_rounds = num_iters // concurrency
                prompt_groups = generate_grouped_prompts(
                    num_rounds, prompts_dir, group_size=concurrency
                )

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
                result = BenchmarkResult(config=cfg, **stats)

                print(f"  Avg latency: {stats['avg_latency']:.4f}s")
                print(f"  Token Throughput (tokens/sec): {stats['throughput']:.4f}")
                print(
                    f"  Request Throughput (req/sec): {stats['request_throughput']:.4f}"
                )
                print(f"  TTFT: {stats['time_to_first_token']:.4f}s")
                if gpu_stats:
                    print(
                        f"  GPU Util avg/max: {gpu_stats.get('gpu_util_avg', 0):.1f}% / {gpu_stats.get('gpu_util_max', 0):.1f}%"
                    )
                    print(
                        f"  GPU Mem avg/max: {gpu_stats.get('mem_used_avg_mb', 0):.0f}MB / {gpu_stats.get('mem_used_max_mb', 0):.0f}MB (total: {gpu_stats.get('mem_total_mb', 0):.0f}MB)"
                    )

            except Exception as e:
                result = BenchmarkResult(
                    config=cfg,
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

            output_file = os.path.join(subdir, "prod_test_new_server.json")
            existing_results = []
            if os.path.exists(output_file):
                try:
                    with open(output_file, "r") as f:
                        existing_results = json.load(f).get("results", [])
                except Exception:
                    pass

            existing_keys = [
                r.get("config", {}).get("concurrency") for r in existing_results
            ]
            if result.config.concurrency not in existing_keys:
                existing_results.append(result.to_dict())

            with open(output_file, "w") as f:
                json.dump(
                    {
                        "metadata": {
                            "model": model,
                            "port": port,
                            "num_iters": num_iters,
                            "concurrency": concurrency,
                            "max_model_len": config.max_model_len,
                            "tensor_parallel_size": TENSOR_PARALLEL_SIZE,
                            "enable_prefix_caching": ENABLE_PREFIX_CACHING,
                        },
                        "results": existing_results,
                    },
                    f,
                    indent=2,
                )

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark vLLM with enable-prefix-caching, tensor-parallel-size=2"
    )
    parser.add_argument("--model", type=str, required=True, help="Model name or path")
    parser.add_argument(
        "--prompts-dir",
        type=str,
        required=True,
        help="Directory containing prompt files",
    )
    parser.add_argument("--port", type=int, default=8000, help="Port for vLLM server")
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
        "--max-model-len", type=int, default=None, help="Max model context length"
    )

    args = parser.parse_args()
    concurrency_levels = [int(x) for x in args.concurrency.split(",")]
    os.makedirs(args.output_dir, exist_ok=True)

    config = BenchmarkConfig(name="prod_test_new", max_model_len=args.max_model_len)

    print(f"Model: {args.model}")
    print(f"max_model_len: {args.max_model_len}")
    print(f"tensor_parallel_size: {TENSOR_PARALLEL_SIZE}")
    print(f"enable_prefix_caching: {ENABLE_PREFIX_CACHING}")
    print(f"Concurrency levels: {concurrency_levels}")
    print(f"Iterations per config: {args.num_iters}")
    print()

    results = run_benchmark(
        model=args.model,
        config=config,
        concurrency_levels=concurrency_levels,
        num_iters=args.num_iters,
        port=args.port,
        output_dir=args.output_dir,
        prompts_dir=args.prompts_dir,
        max_model_len=args.max_model_len,
    )

    print("\n" + "=" * 80)
    print("SUMMARY: prod_test_new Results")
    print("=" * 80)

    for i, result in enumerate([r for r in results if not r.error], 1):
        print(f"\n{i}. Concurrency: {result.config.concurrency}")
        print(f"   Throughput: {result.throughput:.2f} tokens/s")
        print(f"   Avg latency: {result.avg_latency:.4f}s")
        print(f"   P99 latency: {result.p99_latency:.4f}s")

    print("\n" + "=" * 80)


if __name__ == "__main__":
    main()
