#!/usr/bin/env python3
"""
Base utilities for TensorRT-LLM server benchmarks

Provides prompt generation from JSONL files and concurrent request execution.
Server lifecycle is managed externally (e.g., run_benchmarks.sh).
"""

import asyncio
import json
import logging
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

import aiohttp
import numpy

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    filename="benchmark.log",
    filemode="a",
)
logging.getLogger("aiohttp").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

_tokenizer_cache: dict = {}


def get_tokenizer(model: str):
    from transformers import AutoTokenizer
    if model not in _tokenizer_cache:
        _tokenizer_cache[model] = AutoTokenizer.from_pretrained(model)
    return _tokenizer_cache[model]


@runtime_checkable
class BenchmarkConfigProtocol(Protocol):
    concurrency: int

    def to_dict(self) -> Dict[str, Any]: ...


class GPUMonitor:
    """
    Background thread that polls nvidia-smi to collect GPU utilization
    and memory usage during a benchmark run.
    """

    def __init__(self, interval: float = 0.5):
        self.interval = interval
        self._samples: list = []
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _sample_once(self):
        query = "utilization.gpu,memory.used,memory.total"
        try:
            result = subprocess.run(
                [
                    "nvidia-smi",
                    f"--query-gpu={query}",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                for line in result.stdout.strip().splitlines():
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) == 3:
                        try:
                            self._samples.append(
                                {
                                    "ts": time.time(),
                                    "gpu_util": float(parts[0]),
                                    "mem_used_mb": float(parts[1]),
                                    "mem_total_mb": float(parts[2]),
                                }
                            )
                        except ValueError:
                            pass
        except Exception:
            pass

    def _poll(self):
        self._sample_once()
        while not self._stop_event.wait(self.interval):
            self._sample_once()

    def start(self):
        self._samples.clear()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def stop(self) -> dict:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)
        if not self._samples:
            return {}
        gpu_utils = [s["gpu_util"] for s in self._samples]
        mem_used = [s["mem_used_mb"] for s in self._samples]
        mem_total = self._samples[-1]["mem_total_mb"] if self._samples else 0
        return {
            "gpu_util_avg": sum(gpu_utils) / len(gpu_utils),
            "gpu_util_max": max(gpu_utils),
            "mem_used_avg_mb": sum(mem_used) / len(mem_used),
            "mem_used_max_mb": max(mem_used),
            "mem_total_mb": mem_total,
            "sample_count": len(self._samples),
        }


def flexibly_truncate_text(text: str) -> str:
    """Smartly process text to truncate flexibly"""
    if not text:
        return text

    split_symbols = ["...", "?", "~", "*"]
    max_split_idx = -1

    for symbol in split_symbols:
        last_idx = text.rfind(symbol)
        if last_idx > max_split_idx:
            max_split_idx = last_idx

    last_dot_index = text.rfind(".")
    if max_split_idx + 2 < last_dot_index:
        max_split_idx = last_dot_index

    if max_split_idx > 0:
        text = text[:max_split_idx + 1]

    return text


async def generate_completion(
    session: aiohttp.ClientSession,
    base_url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    timeout: int = 600,
    stream: bool = False,
) -> tuple:
    """
    Generate a single completion and return (latency, ttft, output_tokens, prompt_tokens, output_contents)
    """
    start_time = time.perf_counter()

    payload = {
        "model": model,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": 1.0,
        "stream": stream,
        "top_p": 0.9,
        "top_k": 50,
        "min_p": 0.05,
        "repetition_penalty": 1,
        "stop": ["<|im_end|>"],
        "skip_special_tokens": False,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}

    try:
        timeout_obj = aiohttp.ClientTimeout(total=timeout)
        logger.debug("POST %s/completions payload=%s", base_url, payload)
        async with session.post(
            f"{base_url}/v1/completions",
            json=payload,
            timeout=timeout_obj,
        ) as response:
            response.raise_for_status()

            if stream:
                ttft = None
                first_token = True
                last_chunk = None
                text_chunks: list = []

                async for line in response.content:
                    if not line.strip():
                        continue
                    line_str = line.decode("utf-8").strip()
                    if line_str == "data: [DONE]":
                        continue
                    if line_str.startswith("data: "):
                        try:
                            chunk = json.loads(line_str[6:])
                            if first_token:
                                ttft = time.perf_counter() - start_time
                                first_token = False
                            for choice in chunk.get("choices", []):
                                text_chunks.append(choice.get("text", ""))
                            last_chunk = chunk
                        except json.JSONDecodeError:
                            pass

                latency = time.perf_counter() - start_time
                output_tokens = max_tokens
                prompt_tokens = 0
                if last_chunk:
                    usage = last_chunk.get("usage", {})
                    output_tokens = usage.get("completion_tokens", max_tokens)
                    prompt_tokens = usage.get("prompt_tokens", 0)

                origin = "".join(text_chunks)
                output_contents = [{"originContent": origin, "flexibleContent": flexibly_truncate_text(origin)}]
                return latency, ttft, output_tokens, prompt_tokens, output_contents

            else:
                data = await response.json()
                latency = time.perf_counter() - start_time

                output_tokens = max_tokens
                prompt_tokens = 0
                usage = data.get("usage", {})
                if usage:
                    output_tokens = usage.get("completion_tokens", max_tokens)
                    prompt_tokens = usage.get("prompt_tokens", 0)

                output_contents = []
                for choice in data.get("choices", []):
                    origin = choice.get("text", "")
                    output_contents.append({
                        "originContent": origin,
                        "flexibleContent": flexibly_truncate_text(origin),
                    })

                return latency, 0, output_tokens, prompt_tokens, output_contents

    except asyncio.TimeoutError:
        latency = time.perf_counter() - start_time
        print(f"  [TIMEOUT] Request exceeded {timeout}s, aborting after {latency:.1f}s")
        return latency, None, 0, 0, []
    except aiohttp.ClientError as e:
        latency = time.perf_counter() - start_time
        print(f"  [CLIENT ERROR] {type(e).__name__}: {str(e)} (latency: {latency:.1f}s)")
        return latency, None, 0, 0, []
    except Exception as e:
        latency = time.perf_counter() - start_time
        print(f"  [ERROR] {type(e).__name__}: {str(e)} (latency: {latency:.1f}s)")
        return latency, None, 0, 0, []


def generate_grouped_prompts(
    num_rounds: int,
    jsonl_file: str,
    group_size: int = 200,
) -> List[List[str]]:
    """
    Generate prompts grouped by round for KV cache optimization.

    Each JSONL line is a complete conversation. group_size "slots" run in
    parallel; each slot follows one conversation turn-by-turn. When a
    conversation is exhausted the slot picks up the next conversation from
    the file (cycling back to the start if necessary), so every round always
    contains exactly group_size prompts.

    Args:
        num_rounds: Number of rounds (groups) to generate.
                    Total requests = num_rounds * group_size.
        jsonl_file: Path to JSONL file
        group_size: Number of concurrent slots (prompts per round)

    Returns:
        List of num_rounds groups, each containing group_size prompt strings.
    """
    import os

    if not os.path.exists(jsonl_file):
        raise FileNotFoundError(f"JSONL file not found: {jsonl_file}")

    print(f"Loading grouped prompts from: {jsonl_file}")
    print(
        f"num_rounds={num_rounds}, group_size={group_size}, total_requests={num_rounds * group_size}"
    )

    all_convs: List[List[str]] = []
    with open(jsonl_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            turns = [
                msg["chatml_prompt"]
                for msg in data.get("conversations", [])
                if msg.get("role") == "user" and msg.get("chatml_prompt")
            ]
            if turns:
                all_convs.append(turns)

    if not all_convs:
        raise ValueError(f"No valid conversations found in {jsonl_file}")

    print(f"Loaded {len(all_convs):,} conversations")

    slot_conv_idx = list(range(min(group_size, len(all_convs))))
    if len(all_convs) < group_size:
        slot_conv_idx = [i % len(all_convs) for i in range(group_size)]
    slot_turn_idx = [0] * group_size
    next_conv = group_size

    groups: List[List[str]] = []
    for _ in range(num_rounds):
        group: List[str] = []
        for slot in range(group_size):
            conv_idx = slot_conv_idx[slot]
            turn = slot_turn_idx[slot]
            conv = all_convs[conv_idx]

            if turn >= len(conv):
                conv_idx = next_conv % len(all_convs)
                next_conv += 1
                slot_conv_idx[slot] = conv_idx
                slot_turn_idx[slot] = 0
                turn = 0
                conv = all_convs[conv_idx]

            group.append(conv[turn])
            slot_turn_idx[slot] += 1

        groups.append(group)

    print(f"Total groups: {len(groups)}, prompts per group: {group_size}")
    return groups


async def run_grouped_requests(
    base_url: str,
    model: str,
    prompt_groups: List[List[str]],
    max_tokens: int = 64,
    request_timeout: int = 600,
    output_jsonl: Optional[str] = None,
) -> tuple:
    """
    Send prompt groups sequentially to maximize KV cache hits.

    Returns:
        Tuple of (latencies, ttfts, output_tokens_list, flexible_output_tokens, prompt_tokens_list, wall_time, gpu_stats)
    """
    tokenizer = get_tokenizer(model)
    monitor = GPUMonitor(interval=0.5)
    monitor.start()

    wall_start = time.perf_counter()
    all_latencies: List[float] = []
    all_ttfts: List[float] = []
    all_tokens: List[int] = []
    all_flexible_tokens: List[int] = []
    all_prompt_tokens: List[int] = []
    total_errors = 0

    out_fh = open(output_jsonl, "a", encoding="utf-8") if output_jsonl else None

    try:
        async with aiohttp.ClientSession() as session:
            for group_idx, prompts in enumerate(prompt_groups):
                print(
                    f"  [group {group_idx + 1}/{len(prompt_groups)}] "
                    f"sending {len(prompts)} requests concurrently..."
                )
                tasks = [
                    generate_completion(
                        session, base_url, model, p, max_tokens, request_timeout
                    )
                    for p in prompts
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                group_errors = 0
                for result in results:
                    if isinstance(result, BaseException):
                        group_errors += 1
                        continue
                    latency, ttft, output_tokens, prompt_tokens, output_contents = result
                    all_latencies.append(latency)
                    if ttft is not None:
                        all_ttfts.append(ttft)
                    all_tokens.append(output_tokens)
                    all_prompt_tokens.append(prompt_tokens)
                    flexible_len = sum(len(tokenizer.encode(item["flexibleContent"])) for item in output_contents)
                    all_flexible_tokens.append(flexible_len)
                    if out_fh and output_contents:
                        for item in output_contents:
                            out_fh.write(json.dumps(item, ensure_ascii=False) + "\n")
                        out_fh.flush()

                if group_errors:
                    total_errors += group_errors
                    print(f"    [INFO] {group_errors}/{len(tasks)} requests failed")
    finally:
        wall_time = time.perf_counter() - wall_start
        gpu_stats = monitor.stop()
        if out_fh:
            out_fh.close()

    if total_errors:
        print(f"  [INFO] Total errors across all groups: {total_errors}")
    return all_latencies, all_ttfts, all_tokens, all_flexible_tokens, all_prompt_tokens, wall_time, gpu_stats


@dataclass
class BenchmarkResult:
    config: Any
    avg_latency: float
    p50_latency: float
    p90_latency: float
    p99_latency: float
    throughput: float
    request_throughput: float = 0.0
    time_to_first_token: float = 0.0
    gpu_util_avg: float = 0.0
    gpu_util_max: float = 0.0
    mem_used_avg_mb: float = 0.0
    mem_used_max_mb: float = 0.0
    mem_total_mb: float = 0.0
    latencies: List[float] = field(default_factory=list)
    ttfts: List[float] = field(default_factory=list)
    output_tokens: List[int] = field(default_factory=list)
    flexible_output_tokens: List[int] = field(default_factory=list)
    prompt_tokens: List[int] = field(default_factory=list)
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
            "gpu_util_avg": self.gpu_util_avg,
            "gpu_util_max": self.gpu_util_max,
            "mem_used_avg_mb": self.mem_used_avg_mb,
            "mem_used_max_mb": self.mem_used_max_mb,
            "mem_total_mb": self.mem_total_mb,
            "latencies": self.latencies,
            "ttfts": self.ttfts,
            "prompt_tokens": self.prompt_tokens,
            "output_tokens": self.output_tokens,
            "flexible_output_tokens": self.flexible_output_tokens,
        }
        if self.error:
            result["error"] = self.error
        return result


def compute_benchmark_stats(
    latencies: List[float],
    ttfts: List[float],
    output_tokens: List[int],
    flexible_output_tokens: List[int],
    prompt_tokens: List[int],
    wall_times: List[float],
    gpu_stats: Dict,
) -> Dict:
    """Compute standard benchmark statistics from raw measurements."""
    latencies_array = numpy.array(latencies)
    valid_ttfts = [t for t in ttfts if t is not None]
    ttfts_array = numpy.array(valid_ttfts) if valid_ttfts else numpy.array([])

    total_tokens = sum(output_tokens) if output_tokens else 0
    total_wall_time = sum(wall_times) if wall_times else 0
    total_requests = len(latencies)

    return {
        "avg_latency": float(numpy.mean(latencies_array)),
        "p50_latency": float(numpy.percentile(latencies_array, 50)),
        "p90_latency": float(numpy.percentile(latencies_array, 90)),
        "p99_latency": float(numpy.percentile(latencies_array, 99)),
        "throughput": total_tokens / total_wall_time if total_wall_time > 0 else 0.0,
        "request_throughput": total_requests / total_wall_time if total_wall_time > 0 else 0.0,
        "time_to_first_token": float(numpy.mean(ttfts_array)) if len(ttfts_array) > 0 else 0.0,
        "gpu_util_avg": gpu_stats.get("gpu_util_avg", 0.0),
        "gpu_util_max": gpu_stats.get("gpu_util_max", 0.0),
        "mem_used_avg_mb": gpu_stats.get("mem_used_avg_mb", 0.0),
        "mem_used_max_mb": gpu_stats.get("mem_used_max_mb", 0.0),
        "mem_total_mb": gpu_stats.get("mem_total_mb", 0.0),
        "latencies": [float(x) for x in latencies],
        "ttfts": [float(x) for x in valid_ttfts],
        "prompt_tokens": list(prompt_tokens),
        "output_tokens": list(output_tokens),
        "flexible_output_tokens": list(flexible_output_tokens),
    }
