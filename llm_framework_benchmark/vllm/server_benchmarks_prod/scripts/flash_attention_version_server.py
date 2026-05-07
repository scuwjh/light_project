#!/usr/bin/env python3
"""
vLLM FlashAttention Version Benchmark Script (Server-based)

Tests FlashAttention 3 (default on Hopper) vs FlashAttention 4 (available in vLLM >= 0.17.0).

FA4 support was merged in vLLM PR #32974 (released 2025-03-07 in vLLM 0.17.0):
- Blackwell (SM100+, e.g. RTX 5090, B200): FA4 is the default
- Hopper (H100/H20): FA3 is default, FA4 can be forced via --attention-config

Usage:
    python flash_attention_version_server.py --model MODEL_NAME --prompts-dir ./prompts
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

# FA version -> (attention_backend, attention_config)
FA_CONFIGS = {
    "fa3": {
        "attention_backend": "FLASH_ATTN",
        # No flash_attn_version override — uses the default (FA3 on Hopper)
    },
    "fa4": {
        "attention_backend": "FLASH_ATTN",
        "attention_config": '{"flash_attn_version": 4}',
    },
}


@dataclass
class BenchmarkConfig:
    fa_version: str  # "fa3" or "fa4"
    concurrency: int = 0

    def to_dict(self):
        return {"fa_version": self.fa_version, "concurrency": self.concurrency}


def run_benchmark(
    model: str,
    config: BenchmarkConfig,
    concurrency_levels: List[int],
    num_iters: int,
    port: int,
    output_dir: str,
    prompts_dir: str,
    max_model_len: Optional[int] = None,
) -> List[BenchmarkResult]:
    results = []
    total_combos = len(concurrency_levels)
    combo_count = 0

    fa_kwargs = FA_CONFIGS[config.fa_version]

    with ServerManager(
        model=model,
        port=port,
        max_model_len=max_model_len,
        **fa_kwargs,
    ) as server:
        for concurrency in concurrency_levels:
            combo_count += 1
            config.concurrency = concurrency

            print(f"\n[{combo_count}/{total_combos}] fa_version={config.fa_version}")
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
                latencies, ttfts, output_tokens, flexible_output_tokens, prompt_tokens, wall_time, gpu_stats = (
                    asyncio.run(
                        run_grouped_requests(
                            server.base_url,
                            model,
                            prompt_groups,
                        )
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
                        fa_version=config.fa_version,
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
                        fa_version=config.fa_version,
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

            output_file = os.path.join(subdir, "flash_attention_version_server.json")

            existing_results = []
            if os.path.exists(output_file):
                try:
                    with open(output_file, "r") as f:
                        data = json.load(f)
                        existing_results = data.get("results", [])
                except Exception:
                    pass

            existing_keys = [
                (
                    r.get("config", {}).get("fa_version"),
                    r.get("config", {}).get("concurrency"),
                )
                for r in existing_results
            ]
            if (config.fa_version, concurrency) not in existing_keys:
                existing_results.append(result.to_dict())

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


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark vLLM FlashAttention version (FA3 vs FA4)"
    )
    parser.add_argument("--model", type=str, required=True, help="Model name or path")
    parser.add_argument(
        "--prompts-dir",
        type=str,
        required=True,
        help="Path to JSONL prompts file",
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
        "--max-model-len",
        type=int,
        default=None,
        help="Maximum model sequence length",
    )
    parser.add_argument(
        "--fa-versions",
        type=str,
        default="fa4",
        help="Comma-separated FA versions to test: fa3,fa4",
    )

    args = parser.parse_args()

    concurrency_levels = [int(x) for x in args.concurrency.split(",")]
    fa_versions = [v.strip() for v in args.fa_versions.split(",")]

    invalid = [v for v in fa_versions if v not in FA_CONFIGS]
    if invalid:
        parser.error(f"Unknown FA versions: {invalid}. Choose from: {list(FA_CONFIGS)}")

    os.makedirs(args.output_dir, exist_ok=True)

    configs = [BenchmarkConfig(fa_version=v) for v in fa_versions]

    print(f"Testing FA versions: {fa_versions}")
    print(f"Model: {args.model}")
    print(f"Concurrency levels: {concurrency_levels}")
    print(f"Iterations per config: {args.num_iters}")
    print()

    all_results = []
    for i, config in enumerate(configs):
        print(f"\n{'=' * 60}")
        print(
            f"Starting server for config {i + 1}/{len(configs)}: fa_version={config.fa_version}"
        )
        print(f"{'=' * 60}")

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
        all_results.extend(results)

    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY: FA3 vs FA4 Comparison")
    print("=" * 80)

    fa3_results = [
        r for r in all_results if r.config.fa_version == "fa3" and not r.error
    ]
    fa4_results = [
        r for r in all_results if r.config.fa_version == "fa4" and not r.error
    ]

    if fa3_results and fa4_results:
        fa3_avg_tp = sum(r.throughput for r in fa3_results) / len(fa3_results)
        fa4_avg_tp = sum(r.throughput for r in fa4_results) / len(fa4_results)
        improvement = (
            ((fa4_avg_tp - fa3_avg_tp) / fa3_avg_tp) * 100 if fa3_avg_tp > 0 else 0.0
        )

        print(f"\nFA3 avg throughput: {fa3_avg_tp:.2f} tokens/s")
        print(f"FA4 avg throughput: {fa4_avg_tp:.2f} tokens/s")
        print(
            f"FA4 is {improvement:.1f}% {'faster' if improvement > 0 else 'slower'} than FA3"
        )

        print("\nPer-concurrency breakdown:")
        for concurrency in concurrency_levels:
            fa3 = next(
                (r for r in fa3_results if r.config.concurrency == concurrency), None
            )
            fa4 = next(
                (r for r in fa4_results if r.config.concurrency == concurrency), None
            )
            if fa3 and fa4:
                diff = (
                    ((fa4.throughput - fa3.throughput) / fa3.throughput) * 100
                    if fa3.throughput > 0
                    else 0.0
                )
                print(
                    f"  C{concurrency}: FA3={fa3.throughput:.1f} tok/s  FA4={fa4.throughput:.1f} tok/s  "
                    f"({diff:+.1f}%)"
                )

    print("\n" + "=" * 80)
    print(
        "Results saved to subdirectories (e.g., C32/flash_attention_version_server.json)"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()
