#!/usr/bin/env python3
"""
Base utilities for server-based vLLM benchmarks

This module provides common functionality for benchmarks that need to:
1. Start vLLM server with specific configurations
2. Run benchmark requests against the server
3. Stop the server and clean up

Usage:
    from base_server_benchmark import ServerManager, run_concurrent_requests
"""

import asyncio
import os
import signal
import subprocess
import time
from typing import List, Optional

import aiohttp


class ServerManager:
    """Manages vLLM server lifecycle for benchmarking"""

    def __init__(
        self,
        model: str,
        host: str = "0.0.0.0",
        port: int = 8000,
        log_file: Optional[str] = None,
        **server_args,
    ):
        self.model = model
        self.host = host
        self.port = port
        # Set default log file if not provided
        self.log_file = log_file if log_file is not None else f"vllm_server_{port}.log"
        self.server_args = server_args
        self.process: Optional[subprocess.Popen] = None
        self.base_url = f"http://{host}:{port}/v1"

    def _stop_existing_server(self):
        """Stop any existing vLLM server on the same port"""
        port = self.port

        # Method 1: Try to find and kill process using the port
        try:
            result = subprocess.run(
                ["lsof", "-i", f":{port}", "-t"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip():
                pids = result.stdout.strip().split("\n")
                for pid in pids:
                    if pid:
                        try:
                            pid_int = int(pid)
                            print(f"Found process using port {port}, PID: {pid_int}")
                            # Check if it's a vLLM process
                            try:
                                os.kill(pid_int, signal.SIGTERM)
                                print(f"Sent SIGTERM to PID {pid_int}")
                                time.sleep(3)

                                # Check if still running
                                try:
                                    os.kill(
                                        pid_int, 0
                                    )  # This will raise if process doesn't exist
                                    print(
                                        f"Process {pid_int} still running, sending SIGKILL"
                                    )
                                    os.kill(pid_int, signal.SIGKILL)
                                except ProcessLookupError:
                                    print(f"Process {pid_int} stopped gracefully")
                            except ProcessLookupError:
                                pass
                        except (ValueError, OSError, PermissionError):
                            pass
        except subprocess.TimeoutExpired:
            pass
        except FileNotFoundError:
            # lsof not available, try alternative method
            pass

        # Method 2: Kill any vLLM engine processes by name
        try:
            result = subprocess.run(
                ["pgrep", "-f", "VLLM::EngineCore"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip():
                pids = result.stdout.strip().split("\n")
                for pid in pids:
                    if pid:
                        try:
                            pid_int = int(pid)
                            os.kill(pid_int, signal.SIGTERM)
                            print(f"Sent SIGTERM to VLLM EngineCore PID {pid_int}")
                        except (ValueError, ProcessLookupError, PermissionError):
                            pass
                time.sleep(2)

                # Force kill any remaining
                result = subprocess.run(
                    ["pgrep", "-f", "VLLM::EngineCore"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0 and result.stdout.strip():
                    pids = result.stdout.strip().split("\n")
                    for pid in pids:
                        if pid:
                            try:
                                pid_int = int(pid)
                                os.kill(pid_int, signal.SIGKILL)
                                print(f"Sent SIGKILL to VLLM EngineCore PID {pid_int}")
                            except (ValueError, ProcessLookupError, PermissionError):
                                pass
        except subprocess.TimeoutExpired:
            pass
        except FileNotFoundError:
            # pgrep not available
            pass

        # Method 3: Kill any vllm.entrypoints processes
        try:
            result = subprocess.run(
                ["pgrep", "-f", "vllm.entrypoints"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip():
                pids = result.stdout.strip().split("\n")
                for pid in pids:
                    if pid:
                        try:
                            pid_int = int(pid)
                            os.kill(pid_int, signal.SIGTERM)
                            print(f"Sent SIGTERM to vllm.entrypoints PID {pid_int}")
                        except (ValueError, ProcessLookupError, PermissionError):
                            pass
                time.sleep(2)
        except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError):
            pass

        # Give time for cleanup
        time.sleep(2)
        print(f"Cleanup for port {port} complete")

    def start(self, timeout: int = 600):
        """Start vLLM server with configured parameters"""
        # Stop any existing server on this port first
        print(f"Checking for existing vLLM servers on port {self.port}...")
        self._stop_existing_server()

        cmd = [
            "vllm",
            "serve",
            self.model,
            "--host",
            self.host,
            "--port",
            str(self.port),
        ]

        # Add server arguments
        # vLLM CLI uses kebab-case for arguments (e.g., --tensor-parallel-size)
        # Convert Python snake_case to CLI kebab-case
        # Boolean flags use --enable-* or --no-enable-* format
        for key, value in self.server_args.items():
            # Convert python naming to CLI naming (e.g., max_num_seqs -> max-num-seqs)
            cli_key = key.replace("_", "-")
            if isinstance(value, bool):
                # --enforce-eager, --no-enforce-eager
                if cli_key == "enforce-eager":
                    prefix = "enforce-eager" if value else "no-enforce-eager"
                    cmd.append(f"--{prefix}")
                else:
                    # Boolean flags use --enable-* or --no-enable-* format
                    prefix = "enable" if value else "no-enable"
                    cmd.append(f"--{prefix}-{cli_key}")
            else:
                cmd.extend([f"--{cli_key}", str(value)])

        print(f"Starting vLLM server with command: {' '.join(cmd)}")

        # Start server process with log file support
        if self.log_file:
            # Create log file directory if it doesn't exist
            log_dir = os.path.dirname(self.log_file)
            if log_dir:
                os.makedirs(log_dir, exist_ok=True)

            log_handle = open(self.log_file, "w")
            print(f"Server logs will be written to: {self.log_file}")
            self.process = subprocess.Popen(
                cmd,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                text=True,
            )
            self.log_handle = log_handle
        else:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.log_handle = None

        # Wait for server to be ready
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                # Try to connect to the server
                import requests

                response = requests.get(f"http://{self.host}:{self.port}/health")
                if response.status_code == 200:
                    print(f"Server ready at {self.base_url}")
                    return True
            except Exception:
                pass

            # Check if process has died
            if self.process.poll() is not None:
                stdout, stderr = self.process.communicate()
                raise RuntimeError(
                    f"Server process died. stdout: {stdout}, stderr: {stderr}"
                )

            time.sleep(2)

        raise TimeoutError(f"Server failed to start within {timeout} seconds")

    def stop(self):
        """Stop the vLLM server and release GPU memory"""
        if self.process:
            print("Stopping vLLM server...")
            self.process.send_signal(signal.SIGTERM)
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                print("Server didn't stop gracefully, forcing...")
                self.process.kill()
                self.process.wait()

            self.process = None

            # Explicitly release GPU memory and destroy process group
            try:
                import gc

                import torch

                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    # Properly destroy NCCL process group to avoid warnings
                    if torch.distributed.is_initialized():
                        torch.distributed.destroy_process_group()
                    print("GPU memory cleared")
            except ImportError:
                pass

            # Close log file if it was opened
            if hasattr(self, "log_handle") and self.log_handle:
                self.log_handle.close()
                self.log_handle = None

            print("Server stopped")

            # Give some time for cleanup
            time.sleep(5)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()


async def generate_completion(
    session: aiohttp.ClientSession,
    base_url: str,
    model: str,
    prompt_tokens: List[int],
    max_tokens: int,
    timeout: int = 600,
) -> tuple[float, float | None, int]:
    """
    Generate a single completion and return (latency, ttft, output_tokens)

    Args:
        timeout: Request timeout in seconds (default: 600s = 10 minutes)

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
        "temperature": 1.0,
        "top_p": 1.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }

    try:
        timeout_obj = aiohttp.ClientTimeout(total=timeout)
        async with session.post(
            f"{base_url}/completions",
            json=payload,
            timeout=timeout_obj,
        ) as response:
            response.raise_for_status()

            # Read streaming response
            first_token = True
            last_chunk = None
            import json

            async for line in response.content:
                if not line.strip():
                    continue

                line_str = line.decode("utf-8").strip()

                # Skip [DONE] marker
                if line_str == "data: [DONE]":
                    continue

                # Parse data chunks
                if line_str.startswith("data: "):
                    try:
                        data_str = line_str[6:]  # Remove "data: " prefix
                        chunk = json.loads(data_str)

                        # Record TTFT on first token
                        if first_token:
                            ttft = time.perf_counter() - start_time
                            first_token = False

                        # Keep the last chunk for usage info
                        last_chunk = chunk

                    except json.JSONDecodeError:
                        pass

            end_time = time.perf_counter()
            latency = end_time - start_time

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


async def run_concurrent_requests(
    base_url: str,
    model: str,
    content_length: int,
    concurrency: int,
    request_timeout: int = 600,
    seed: int | None = None,
) -> tuple[List[float], List[float], List[int], float]:
    """
    Run concurrent requests and return lists of (latencies, ttfts, output_tokens, wall_time)

    Args:
        request_timeout: Timeout for each individual request in seconds

    Returns:
        Tuple of (latencies, ttfts, output_tokens_list, wall_time)
        wall_time: Actual wall-clock time for all concurrent requests
    """
    import time as time_module

    import numpy

    wall_start = time_module.perf_counter()

    dummy_prompt_token_ids = numpy.random.default_rng(seed).integers(
        10000, size=(concurrency, content_length)
    )

    async with aiohttp.ClientSession() as session:
        tasks = []
        for prompt_tokens in dummy_prompt_token_ids.tolist():
            task = generate_completion(
                session, base_url, model, prompt_tokens, content_length, request_timeout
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
            latency, ttft, output_tokens = result
            latencies.append(latency)
            ttfts.append(ttft)
            output_tokens_list.append(output_tokens)

        if error_count > 0:
            print(f"  [INFO] {error_count}/{len(tasks)} requests failed or timed out")

        wall_end = time_module.perf_counter()
        wall_time = wall_end - wall_start

        return latencies, ttfts, output_tokens_list, wall_time


async def run_concurrent_requests_with_prompts(
    base_url: str,
    model: str,
    prompts: List[List[int]],
    content_length: int,
    request_timeout: int = 600,
) -> tuple[List[float], List[float], List[int], float]:
    """
    Run concurrent requests with pre-generated prompts and return lists of (latencies, ttfts, output_tokens, wall_time).

    This is useful for testing prefix caching where prompts share common prefixes.

    Args:
        request_timeout: Timeout for each individual request in seconds

    Returns:
        Tuple of (latencies, ttfts, output_tokens_list, wall_time)
        wall_time: Actual wall-clock time for all concurrent requests
    """
    import time as time_module

    wall_start = time_module.perf_counter()

    async with aiohttp.ClientSession() as session:
        tasks = []
        for prompt_tokens in prompts:
            task = generate_completion(
                session, base_url, model, prompt_tokens, content_length, request_timeout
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
            latency, ttft, output_tokens = result
            latencies.append(latency)
            ttfts.append(ttft)
            output_tokens_list.append(output_tokens)

        if error_count > 0:
            print(f"  [INFO] {error_count}/{len(tasks)} requests failed or timed out")

        wall_end = time_module.perf_counter()
        wall_time = wall_end - wall_start

        return latencies, ttfts, output_tokens_list, wall_time
