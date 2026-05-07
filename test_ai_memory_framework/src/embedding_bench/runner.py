from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import numpy as np

from src.embedding_bench.schema import (
    BenchConfig,
    ConcurrencyResult,
    DefaultsConfig,
    GroupConfig,
    GroupResult,
)

# ---------------------------------------------------------------------------
# vLLM process lifecycle
# ---------------------------------------------------------------------------


def _normalize_command(cmd: str) -> str:
    """Normalize whitespace so identical commands with different formatting match."""
    return " ".join(cmd.split())


class VllmProcessManager:
    """Manages a single vLLM subprocess, reuses when command is identical."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None  # type: ignore[type-arg]
        self._current_cmd: str = ""

    def ensure_running(
        self,
        command: str,
        startup_timeout: int,
        health_url: str,
        cuda_visible_devices: str | None = None,
        vllm_path: str | None = None,
    ) -> None:
        normalized = _normalize_command(command)
        if self._proc is not None and self._proc.poll() is None and self._current_cmd == normalized:
            return  # already running with same command

        self.stop()
        self._start(normalized, startup_timeout, health_url, cuda_visible_devices, vllm_path)

    def _start(
        self,
        command: str,
        startup_timeout: int,
        health_url: str,
        cuda_visible_devices: str | None,
        vllm_path: str | None,
    ) -> None:
        log_dir = Path("logs/embedding_bench")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "vllm.log"

        env = os.environ.copy()
        if cuda_visible_devices is not None:
            env["CUDA_VISIBLE_DEVICES"] = cuda_visible_devices

        # Replace bare 'vllm' with the specified vllm_path if provided
        actual_command = command
        if vllm_path is not None:
            # Replace only the leading 'vllm ' token
            if actual_command.startswith("vllm "):
                actual_command = vllm_path + actual_command[4:]

        print(f"[vllm] log → {log_file.as_posix()}")
        if cuda_visible_devices is not None:
            print(f"[vllm] CUDA_VISIBLE_DEVICES={cuda_visible_devices}")
        if vllm_path is not None:
            print(f"[vllm] using vllm_path={vllm_path}")

        with open(log_file, "a", encoding="utf-8") as lf:
            self._proc = subprocess.Popen(
                actual_command,
                shell=True,
                env=env,
                stdout=lf,
                stderr=lf,
                preexec_fn=os.setsid,
            )
        self._current_cmd = command
        _wait_for_health(health_url, startup_timeout)

    def stop(self) -> None:
        if self._proc is None:
            return
        try:
            pgid = os.getpgid(self._proc.pid)
            os.killpg(pgid, signal.SIGTERM)
            self._proc.wait(timeout=15)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                pgid = os.getpgid(self._proc.pid)
                os.killpg(pgid, signal.SIGKILL)
                self._proc.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
        self._proc = None
        self._current_cmd = ""
        # give GPU memory a moment to release
        time.sleep(3)


def _wait_for_health(health_url: str, timeout: int) -> None:
    """Poll GET /v1/models until success or timeout."""
    import urllib.request
    import urllib.error

    # derive models endpoint from embeddings url
    base = health_url.rsplit("/", 1)[0]  # strip last segment
    models_url = f"{base}/models"

    deadline = time.monotonic() + timeout
    last_exc: Exception | None = None
    while time.monotonic() < deadline:
        try:
            req = urllib.request.Request(models_url, method="GET")
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
        time.sleep(2)
    msg = f"vLLM health check timed out after {timeout}s at {models_url}"
    if last_exc:
        msg += f" (last error: {last_exc})"
    raise TimeoutError(msg)


# ---------------------------------------------------------------------------
# Benchmark core
# ---------------------------------------------------------------------------


def _build_request_body(text: str, model: str, dimensions: int | None) -> dict:
    body: dict = {"input": text, "model": model}
    if dimensions is not None:
        body["dimensions"] = dimensions
    return body


async def _worker(
    session: aiohttp.ClientSession,
    url: str,
    model: str,
    dimensions: int | None,
    texts: list[str],
    latencies: list[float],
    errors: list[str],
    stop_event: asyncio.Event,
) -> None:
    idx = 0
    while not stop_event.is_set():
        text = texts[idx % len(texts)]
        idx += 1
        body = _build_request_body(text, model, dimensions)
        t0 = time.perf_counter()
        try:
            async with session.post(url, json=body) as resp:
                await resp.read()
                elapsed_ms = (time.perf_counter() - t0) * 1000
                if resp.status == 200:
                    latencies.append(elapsed_ms)
                else:
                    errors.append(f"HTTP {resp.status}")
                    latencies.append(elapsed_ms)
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = (time.perf_counter() - t0) * 1000
            errors.append(str(exc))
            latencies.append(elapsed_ms)


async def _run_concurrency_level(
    url: str,
    model: str,
    dimensions: int | None,
    texts: list[str],
    concurrency: int,
    duration: int,
) -> ConcurrencyResult:
    latencies: list[float] = []
    errors: list[str] = []
    stop_event = asyncio.Event()

    connector = aiohttp.TCPConnector(limit=concurrency + 10)
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        tasks = [
            asyncio.create_task(
                _worker(session, url, model, dimensions, texts, latencies, errors, stop_event)
            )
            for _ in range(concurrency)
        ]
        await asyncio.sleep(duration)
        stop_event.set()
        await asyncio.gather(*tasks, return_exceptions=True)

    if not latencies:
        return ConcurrencyResult(
            concurrency=concurrency,
            total=0, successful=0, failed=len(errors),
            avg_ms=0, p10_ms=0, p50_ms=0, p90_ms=0, p99_ms=0, max_ms=0,
            qps=0, error_rate=1.0 if errors else 0.0,
        )

    arr = np.array(latencies)
    total = len(latencies)
    failed = len(errors)
    successful = total - failed

    return ConcurrencyResult(
        concurrency=concurrency,
        total=total,
        successful=successful,
        failed=failed,
        avg_ms=round(float(np.mean(arr)), 2),
        p10_ms=round(float(np.percentile(arr, 10)), 2),
        p50_ms=round(float(np.percentile(arr, 50)), 2),
        p90_ms=round(float(np.percentile(arr, 90)), 2),
        p99_ms=round(float(np.percentile(arr, 99)), 2),
        max_ms=round(float(np.max(arr)), 2),
        qps=round(total / duration, 2),
        error_rate=round(failed / total, 4) if total > 0 else 0.0,
    )


async def _warmup(url: str, model: str, dimensions: int | None, texts: list[str], n: int) -> None:
    """Send warmup requests and discard results."""
    connector = aiohttp.TCPConnector(limit=n + 5)
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        for i in range(n):
            body = _build_request_body(texts[i % len(texts)], model, dimensions)
            try:
                async with session.post(url, json=body) as resp:
                    await resp.read()
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------------------
# Resolved config helpers
# ---------------------------------------------------------------------------


def _resolve_group(group: GroupConfig, defaults: DefaultsConfig) -> tuple[list[int], int, int]:
    """Return (concurrency_list, duration, warmup_requests) with defaults applied."""
    concurrency = group.concurrency or defaults.concurrency
    duration = group.duration or defaults.duration
    warmup = group.warmup_requests if group.warmup_requests is not None else defaults.warmup_requests
    return concurrency, duration, warmup


# ---------------------------------------------------------------------------
# Terminal output
# ---------------------------------------------------------------------------


def print_group_table(group_name: str, results: list[ConcurrencyResult]) -> None:
    """Print a formatted table for one group."""
    header = f"{'concur':>6} | {'total':>7} | {'avg':>8} | {'p10':>8} | {'p50':>8} | {'p90':>8} | {'p99':>8} | {'max':>8} | {'QPS':>8} | {'err%':>6}"
    sep = "-" * len(header)

    print(f"\n  Group: {group_name}")
    print(f"  {sep}")
    print(f"  {header}")
    print(f"  {sep}")
    for r in results:
        row = (
            f"{r.concurrency:>6} | {r.total:>7} | {r.avg_ms:>7.1f}ms | {r.p10_ms:>7.1f}ms | "
            f"{r.p50_ms:>7.1f}ms | {r.p90_ms:>7.1f}ms | {r.p99_ms:>7.1f}ms | {r.max_ms:>7.1f}ms | "
            f"{r.qps:>8.1f} | {r.error_rate * 100:>5.1f}%"
        )
        print(f"  {row}")
    print(f"  {sep}\n")


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------


async def run_benchmark(config: BenchConfig, project_root: Path) -> list[GroupResult]:
    """Execute the full benchmark pipeline."""
    defaults = config.defaults
    data_path = project_root / defaults.data_file
    output_path = project_root / defaults.output_file

    with open(data_path, encoding="utf-8") as f:
        texts: list[str] = [json.loads(line) for line in f if line.strip()]
    if not texts:
        raise ValueError(f"No test texts found in {data_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    manager = VllmProcessManager()
    all_results: list[GroupResult] = []

    try:
        for group in config.groups:
            concurrency_list, duration, warmup_n = _resolve_group(group, defaults)

            # start / reuse vLLM
            print(f"[vllm] ensuring server for group '{group.name}' ...")
            manager.ensure_running(
                group.vllm_command,
                defaults.startup_timeout,
                group.url,
                cuda_visible_devices=group.cuda_visible_devices,
                vllm_path=group.vllm_path,
            )
            print(f"[vllm] server ready.")

            # warmup
            print(f"[warmup] sending {warmup_n} requests (discarded) ...")
            await _warmup(group.url, group.model, group.dimensions, texts, warmup_n)
            print(f"[warmup] done.")

            # benchmark each concurrency level
            concurrency_results: list[ConcurrencyResult] = []
            for c in concurrency_list:
                print(f"[bench] group='{group.name}' concurrency={c} duration={duration}s ...")
                result = await _run_concurrency_level(
                    group.url, group.model, group.dimensions, texts, c, duration,
                )
                concurrency_results.append(result)
                print(f"[bench] done: avg={result.avg_ms:.1f}ms qps={result.qps:.1f}")

            # print table
            print_group_table(group.name, concurrency_results)

            # build group result
            group_result = GroupResult(
                timestamp=datetime.now(tz=timezone.utc).isoformat(),
                group_name=group.name,
                model=group.model,
                dimensions=group.dimensions,
                vllm_command=_normalize_command(group.vllm_command),
                results=concurrency_results,
            )
            all_results.append(group_result)

            # append JSONL
            with open(output_path, "a", encoding="utf-8") as f:
                f.write(group_result.model_dump_json() + "\n")
            print(f"[output] appended to {output_path}")

    finally:
        manager.stop()

    return all_results
