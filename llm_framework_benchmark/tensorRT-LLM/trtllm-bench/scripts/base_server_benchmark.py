#!/usr/bin/env python3
"""
Base utilities for TensorRT-LLM server benchmarks

This module provides common functionality for benchmarks that need to:
1. Send requests to TensorRT-LLM server
2. Measure performance metrics (latency, throughput, TTFT)
3. Handle concurrent requests

Usage:
    from base_server_benchmark import send_request, run_concurrent_requests
"""

import asyncio
import random
import time
from typing import Dict, List, Optional

import aiohttp


async def send_chat_completion(
    session: aiohttp.ClientSession,
    base_url: str,
    model: str,
    prompt_tokens: List[int],
    max_tokens: int = 32,
    temperature: float = 1.0,
    timeout: int = 400,
) -> tuple[float, Optional[float], int]:
    """
    Send a chat completion request and return (latency, ttft, output_tokens)

    Args:
        session: aiohttp client session
        base_url: Base URL of the server (e.g., http://localhost:8000)
        model: Model name
        prompt_tokens: Prompt token IDs
        max_tokens: Maximum tokens to generate
        temperature: Sampling temperature
        timeout: Request timeout in seconds

    Returns:
        Tuple of (latency, ttft, output_tokens)
        ttft: Time to first token, or None if no tokens were generated
        output_tokens: Number of tokens actually generated
    """
    start_time = time.perf_counter()
    ttft = None

    payload = {
        "model": model,
        "prompt": prompt_tokens,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,  # Enable streaming to measure TTFT accurately
        "stream_options": {"include_usage": True},
    }

    try:
        timeout_obj = aiohttp.ClientTimeout(total=timeout)
        async with session.post(
            f"{base_url}/v1/completions",
            json=payload,
            timeout=timeout_obj,
        ) as response:
            if response.status != 200:
                text = await response.text()
                print(f"  [ERROR] Status {response.status}: {text}")
            response.raise_for_status()

            # Handle streaming response
            first_token_received = False
            last_chunk = None
            import json

            async for line in response.content:
                if not line:
                    continue

                line_str = line.decode("utf-8").strip()

                # Skip empty lines and comments
                if not line_str or line_str.startswith(":"):
                    continue

                # Parse SSE format: "data: {...}"
                if line_str.startswith("data: "):
                    data_str = line_str[6:]  # Remove "data: " prefix

                    # Check for stream end marker
                    if data_str == "[DONE]":
                        break

                    try:
                        chunk_data = json.loads(data_str)

                        # Record TTFT on first token
                        if not first_token_received:
                            ttft = time.perf_counter() - start_time
                            first_token_received = True

                        # Keep the last chunk for usage info
                        last_chunk = chunk_data

                    except json.JSONDecodeError:
                        continue

            end_time = time.perf_counter()
            latency = end_time - start_time

            # If no tokens received, set ttft to latency
            if not first_token_received:
                ttft = latency

            # Extract actual tokens from usage field (guaranteed to be present with stream_options)
            output_tokens = max_tokens  # Default fallback
            if last_chunk:
                usage = last_chunk.get("usage", {})
                if usage and "completion_tokens" in usage:
                    output_tokens = usage["completion_tokens"]

            return latency, ttft, output_tokens

    except asyncio.TimeoutError:
        latency = time.perf_counter() - start_time
        print(f"  [TIMEOUT] Request exceeded {timeout}s, aborting after {latency:.1f}s")
        return latency, None, 0
    except aiohttp.ClientError as e:
        latency = time.perf_counter() - start_time
        print(
            f"  [CLIENT ERROR] {type(e).__name__}: {str(e)} (latency: {latency:.1f}s)"
        )
        return latency, None, 0
    except Exception as e:
        latency = time.perf_counter() - start_time
        print(f"  [ERROR] {type(e).__name__}: {str(e)} (latency: {latency:.1f}s)")
        return latency, None, 0


async def run_concurrent_chat_requests(
    base_url: str,
    model: str,
    prompts: List[List[int]],
    max_tokens: int = 32,
    temperature: float = 1.0,
    request_timeout: int = 400,
) -> tuple[List[float], List[float], int, List[int], float]:
    """
    Run concurrent chat completion requests

    Args:
        base_url: Base URL of the server
        model: Model name
        prompts: List of prompt token ID lists to send
        max_tokens: Maximum tokens per request
        temperature: Sampling temperature
        request_timeout: Timeout for each request

    Returns:
        Tuple of (latencies, ttfts, error_count, output_tokens_list, wall_time)
        output_tokens_list: List of actual tokens generated for each successful request
        wall_time: Actual wall-clock time for all concurrent requests
    """
    import time as time_module

    wall_start = time_module.perf_counter()

    async with aiohttp.ClientSession() as session:
        tasks = []
        for prompt_tokens in prompts:
            task = send_chat_completion(
                session,
                base_url,
                model,
                prompt_tokens,
                max_tokens,
                temperature,
                request_timeout,
            )
            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        latencies = []
        ttfts = []
        output_tokens_list = []
        error_count = 0

        for result in results:
            if isinstance(result, Exception):
                error_count += 1
                continue
            # result is tuple[float, Optional[float], int]
            latency, ttft, output_tokens = result
            if latency > 0:
                latencies.append(latency)
                output_tokens_list.append(output_tokens)
            if ttft is not None:
                ttfts.append(ttft)
            else:
                error_count += 1

        if error_count > 0:
            print(f"  [INFO] {error_count}/{len(tasks)} requests failed or timed out")

        wall_end = time_module.perf_counter()
        wall_time = wall_end - wall_start

        return latencies, ttfts, error_count, output_tokens_list, wall_time


def generate_test_prompts(
    count: int, prompt_len: int = 100, vocab_size: int = 10000, seed: int | None = None
) -> List[List[int]]:
    """
    Generate test prompts for benchmarking using random token IDs.

    Args:
        count: Number of prompts to generate
        prompt_len: Length of random token IDs to generate
        vocab_size: Vocabulary size for random token IDs
        seed: Random seed for reproducibility

    Returns:
        List of prompts (lists of integers)
    """
    rng = random.Random(seed)
    prompts = []
    for _ in range(count):
        # Generate random token IDs, avoiding common control tokens (0-100)
        token_ids = [rng.randint(101, vocab_size - 1) for _ in range(prompt_len)]
        prompts.append(token_ids)
    return prompts


def calculate_metrics(
    latencies: List[float],
    ttfts: List[float],
    total_tokens: int,
    wall_time: float,
    num_requests: int,
) -> Dict[str, float]:
    """
    Calculate performance metrics from latency and TTFT data

    Args:
        latencies: List of latency values
        ttfts: List of time-to-first-token values
        total_tokens: Total number of tokens actually generated (sum of all requests)
        wall_time: Actual wall-clock time for all requests (seconds)
        num_requests: Total number of requests

    Returns:
        Dictionary of metrics including:
        - avg_latency, p50/p90/p99_latency: Latency percentiles
        - token_throughput: Tokens per second (TPS)
        - request_throughput: Requests per second (RPS)
        - avg_ttft: Average time to first token
    """
    import numpy as np

    if not latencies:
        return {
            "avg_latency": 0.0,
            "p50_latency": 0.0,
            "p90_latency": 0.0,
            "p99_latency": 0.0,
            "token_throughput": 0.0,
            "request_throughput": 0.0,
            "avg_ttft": 0.0,
        }

    latencies_array = np.array(latencies)

    metrics = {
        "avg_latency": float(np.mean(latencies_array)),
        "p50_latency": float(np.percentile(latencies_array, 50)),
        "p90_latency": float(np.percentile(latencies_array, 90)),
        "p99_latency": float(np.percentile(latencies_array, 99)),
    }

    # Calculate throughput using wall-clock time
    if wall_time > 0:
        metrics["token_throughput"] = total_tokens / wall_time  # TPS
        metrics["request_throughput"] = num_requests / wall_time  # RPS
    else:
        metrics["token_throughput"] = 0.0
        metrics["request_throughput"] = 0.0

    # Calculate average TTFT
    if ttfts:
        ttfts_array = np.array([t for t in ttfts if t is not None])
        if len(ttfts_array) > 0:
            metrics["avg_ttft"] = float(np.mean(ttfts_array))
        else:
            metrics["avg_ttft"] = 0.0
    else:
        metrics["avg_ttft"] = 0.0

    # Keep backward compatibility with "throughput" key
    metrics["throughput"] = metrics["token_throughput"]

    return metrics
