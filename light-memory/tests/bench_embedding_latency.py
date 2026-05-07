#!/usr/bin/env python3
"""Benchmark embedding service latency.

Reads embedding config from a TOML file, sends N requests concurrently,
and reports latency statistics (min / max / mean / p50 / p95 / p99).

Usage:
    python tests/bench_embedding_latency.py
    python tests/bench_embedding_latency.py --config configs/light_memory.dev.real.toml
    python tests/bench_embedding_latency.py --total 200 --concurrency 20
"""

import argparse
import asyncio
import statistics
import time
import tomllib
from pathlib import Path
from typing import Any

from openai import AsyncOpenAI

# 20 hardcoded texts: 5 short / 10 medium / 5 long
TEXTS: list[str] = [
    # --- Short (< 50 chars) ---
    "User prefers coffee over tea.",
    "Sophia borrowed money from Mike for groceries.",
    "Alexander lives alone in a luxurious apartment.",
    "用户喜欢在晚上独自喝酒。",
    "The user moved to Seattle last month.",
    # --- Medium (50–200 chars) ---
    "Jake is a single father who raised his daughter Emily alone since her mother died during childbirth six years ago.",
    "Roxie runs three mornings a week, about 5 kilometers each time, to manage stress before interviews.",
    "The user started a new UX research job in Seattle after completing a panel interview the day before.",
    "Aiden previously worked as a hunter and trapper to provide food for his family before moving to the city.",
    "Tommy prefers straightforward communication, heavy eye contact, and responds well to consistency and calm reassurance.",
    "用户相信自己从未被如此深爱过，对当前的感情依赖程度很深，难以接受分离。",
    "Sophia is a female paralegal who lives in a downtown condo in the same building as her colleague Patrick.",
    "The user is cutting down on coffee after 3 PM to fix sleep quality after weeks of poor rest.",
    "Verona feels judged for past actions and actively avoids situations where she might be judged by others.",
    "用户每周早上进行全身力量训练和轻度有氧运动，目前体重185磅，身高6英尺2英寸，尚未系统记录体型数据。",
    # --- Long (> 200 chars) ---
    (
        "Shawn is a wealthy man who paid the user's father's medical bills and signed a contract "
        "establishing a dominant-subordinate relationship. He sits in an expensive leather chair "
        "in his penthouse office. He and the user refer to each other with affectionate terms and "
        "are planning to wait one to two years before having children together."
    ),
    (
        "Adrian was a human male who attempted to end his life and later woke up as a vampire in a "
        "dimly lit room on a soft bed. His senses are now heightened, he no longer ages, requires "
        "blood to survive, and struggles to control his new vampiric instincts and hunger. He was "
        "turned by the assistant's blood and is still learning to manage the transformation."
    ),
    (
        "Mike is a male with a muscular physique who bears extensive physical scars and burns covering "
        "his chest, back, arms, and stomach from past trauma. He hates being shirtless due to low "
        "self-esteem about his body. He works out five mornings per week with a full-body strength "
        "training plan, currently weighs 185 lbs, stands 6 feet 2 inches tall, and has not "
        "previously tracked body measurements or progress."
    ),
    (
        "用户最近搬进了西雅图的新公寓，完成了大部分搬家工作。她在新公司的入职日期定在下周一，同时明天还有另一家公司的终面。"
        "她每周跑步三次，每次约5公里，用运动来保持心理稳定。她正在尝试下午3点后不喝咖啡，以改善睡眠质量。"
        "她和姐妹的关系有所修复，周日进行了一次平静的电话交流，双方同意继续保持联系。"
    ),
    (
        "Shawn, a 25-year-old widower, became a father at age 19 when his partner died during "
        "childbirth. His daughter Emily is now six years old and he has raised her entirely on his "
        "own. He describes himself as calm, strong, and alone. He has endured significant personal "
        "loss and trauma, and people tend to avoid him because of the emotional weight he carries. "
        "His father cannot bear the thought of losing another person, which adds further emotional "
        "burden to Shawn's daily life."
    ),
]

assert len(TEXTS) == 20, f"Expected 20 texts, got {len(TEXTS)}"


def load_embedder_config(config_path: str) -> dict[str, Any]:
    """Parse TOML config and return the [mem0.embedder.config] section."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with path.open("rb") as f:
        data = tomllib.load(f)
    try:
        return data["mem0"]["embedder"]["config"]
    except KeyError as e:
        raise KeyError(f"Missing key in config: {e}. Expected [mem0.embedder.config] section.") from e


def build_client(cfg: dict[str, Any]) -> AsyncOpenAI:
    """Build AsyncOpenAI client from embedder config dict."""
    return AsyncOpenAI(
        api_key=cfg["api_key"],
        base_url=cfg.get("openai_base_url"),
        default_headers=cfg.get("default_headers", {}),
    )


async def embed_one(
    client: AsyncOpenAI,
    model: str,
    text: str,
    semaphore: asyncio.Semaphore,
    idx: int,
) -> float | None:
    """Send one embedding request; return latency in seconds, or None on failure."""
    async with semaphore:
        t0 = time.perf_counter()
        try:
            await client.embeddings.create(input=[text], model=model)
            return time.perf_counter() - t0
        except Exception as exc:
            print(f"  [FAIL #{idx}] {type(exc).__name__}: {exc}")
            return None


def _percentile(data: list[float], p: int) -> float:
    sorted_data = sorted(data)
    idx = (len(sorted_data) - 1) * p / 100
    lo = int(idx)
    hi = min(lo + 1, len(sorted_data) - 1)
    return sorted_data[lo] + (sorted_data[hi] - sorted_data[lo]) * (idx - lo)


def print_stats(latencies: list[float], total: int, elapsed: float) -> None:
    success = len(latencies)
    failed = total - success
    print(f"\n{'=' * 52}")
    print(f"  总请求数    : {total}")
    print(f"  成功        : {success}")
    print(f"  失败        : {failed}")
    if latencies:
        print(f"\n  延时统计 (秒)")
        print(f"  min         : {min(latencies):.3f}")
        print(f"  max         : {max(latencies):.3f}")
        print(f"  mean        : {statistics.mean(latencies):.3f}")
        print(f"  p50 (中位数): {statistics.median(latencies):.3f}")
        print(f"  p95         : {_percentile(latencies, 95):.3f}")
        print(f"  p99         : {_percentile(latencies, 99):.3f}")
    print(f"\n  总耗时      : {elapsed:.2f}s  ({total / elapsed:.1f} req/s)")
    print(f"{'=' * 52}\n")


async def run_bench(config_path: str, total: int, concurrency: int) -> None:
    cfg = load_embedder_config(config_path)
    model: str = cfg["model"]
    base_url: str = cfg.get("openai_base_url", "(default)")
    client = build_client(cfg)

    print(f"Config      : {config_path}")
    print(f"Model       : {model}")
    print(f"Base URL    : {base_url}")
    print(f"Total       : {total} requests")
    print(f"Concurrency : {concurrency}")
    print(f"Text pool   : {len(TEXTS)} texts (cycling)\n")
    print("Running...", flush=True)

    semaphore = asyncio.Semaphore(concurrency)
    tasks = [
        embed_one(client, model, TEXTS[i % len(TEXTS)], semaphore, i)
        for i in range(total)
    ]

    t_start = time.perf_counter()
    results: list[float | None] = await asyncio.gather(*tasks)
    elapsed = time.perf_counter() - t_start

    latencies = [r for r in results if r is not None]
    print_stats(latencies, total, elapsed)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark embedding service latency",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--config",
        default="configs/light_memory.dev.real.toml",
        help="Path to TOML config file",
    )
    parser.add_argument(
        "--total",
        type=int,
        default=100,
        help="Total number of requests to send",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=10,
        help="Max concurrent requests in flight",
    )
    args = parser.parse_args()
    asyncio.run(run_bench(args.config, args.total, args.concurrency))


if __name__ == "__main__":
    main()
