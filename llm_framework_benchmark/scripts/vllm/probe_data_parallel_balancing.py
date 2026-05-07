#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib import error, parse, request


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="向 vLLM 发送一小批请求，并对比 /metrics 中各 engine 的计数变化。"
    )
    parser.add_argument(
        "--server-base-url",
        required=True,
        help="vLLM OpenAI 接口地址，例如 http://127.0.0.1:9090/v1",
    )
    parser.add_argument(
        "--request-count",
        type=int,
        default=8,
        help="总请求数，默认 8。",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="并发数，默认 4。",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=8,
        help="每个请求的最大输出 token 数，默认 8。",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.0,
        help="采样温度，默认 0。",
    )
    parser.add_argument(
        "--prompt-prefix",
        default="dp-balance-probe",
        help="构造 prompt 时使用的前缀。",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=60.0,
        help="单个 HTTP 请求超时时间，默认 60 秒。",
    )
    parser.add_argument(
        "--output-json",
        help="可选，保存结果 JSON 的路径。",
    )
    return parser.parse_args()


def json_request(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout_seconds: float,
) -> tuple[int, Any]:
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url, data=body, method=method, headers=headers)
    with request.urlopen(req, timeout=timeout_seconds) as response:
        status_code = response.getcode()
        content = response.read().decode("utf-8")
    return status_code, json.loads(content)


def text_request(url: str, *, timeout_seconds: float) -> tuple[int, str]:
    req = request.Request(url, headers={"Accept": "text/plain"})
    with request.urlopen(req, timeout=timeout_seconds) as response:
        status_code = response.getcode()
        content = response.read().decode("utf-8")
    return status_code, content


def derive_root_url(server_base_url: str) -> str:
    parsed = parse.urlsplit(server_base_url.rstrip("/"))
    path = parsed.path
    if path.endswith("/v1"):
        path = path[:-3]
    rebuilt = parsed._replace(path=path.rstrip("/"), query="", fragment="")
    return parse.urlunsplit(rebuilt).rstrip("/")


def discover_model_id(server_base_url: str, timeout_seconds: float) -> str:
    _, payload = json_request(
        f"{server_base_url.rstrip('/')}/models",
        timeout_seconds=timeout_seconds,
    )
    data = payload.get("data", [])
    if not data:
        raise RuntimeError("/v1/models 未返回任何模型")
    return data[0]["id"]


def send_one_completion(
    *,
    server_base_url: str,
    model_id: str,
    prompt_prefix: str,
    request_index: int,
    max_tokens: int,
    temperature: float,
    timeout_seconds: float,
) -> dict[str, Any]:
    prompt = f"{prompt_prefix} request={request_index} answer briefly."
    payload = {
        "model": model_id,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    started_at = time.perf_counter()
    try:
        status_code, response_json = json_request(
            f"{server_base_url.rstrip('/')}/completions",
            method="POST",
            payload=payload,
            timeout_seconds=timeout_seconds,
        )
        latency_ms = (time.perf_counter() - started_at) * 1000
        choices = response_json.get("choices", [])
        text = choices[0].get("text", "") if choices else ""
        return {
            "request_index": request_index,
            "ok": True,
            "status_code": status_code,
            "latency_ms": round(latency_ms, 3),
            "response_id": response_json.get("id"),
            "text_preview": text[:120],
        }
    except error.HTTPError as exc:
        latency_ms = (time.perf_counter() - started_at) * 1000
        body = exc.read().decode("utf-8", errors="replace")
        return {
            "request_index": request_index,
            "ok": False,
            "status_code": exc.code,
            "latency_ms": round(latency_ms, 3),
            "error": body[:500],
        }
    except Exception as exc:  # pragma: no cover - 真实探测脚本容错即可
        latency_ms = (time.perf_counter() - started_at) * 1000
        return {
            "request_index": request_index,
            "ok": False,
            "status_code": None,
            "latency_ms": round(latency_ms, 3),
            "error": str(exc),
        }


def parse_engine_metric_counts(metrics_text: str) -> dict[tuple[str, str], float]:
    counts: dict[tuple[str, str], float] = {}
    for raw_line in metrics_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "{engine=" not in line:
            continue
        if not line.split("{", 1)[0].endswith("_count"):
            continue
        if "request" not in line:
            continue

        metric_name, rest = line.split("{", 1)
        labels_str, value_str = rest.split("}", 1)
        labels = {}
        for label_item in labels_str.split(","):
            key, value = label_item.split("=", 1)
            labels[key] = value.strip('"')

        engine = labels.get("engine")
        if engine is None:
            continue

        try:
            value = float(value_str.strip())
        except ValueError:
            continue
        counts[(metric_name, engine)] = value
    return counts


def summarize_metric_deltas(
    before_metrics: str,
    after_metrics: str,
) -> dict[str, dict[str, float]]:
    before = parse_engine_metric_counts(before_metrics)
    after = parse_engine_metric_counts(after_metrics)

    per_engine: dict[str, dict[str, float]] = {}
    for metric_name, engine in sorted(after):
        delta = after[(metric_name, engine)] - before.get((metric_name, engine), 0.0)
        if delta <= 0:
            continue
        per_engine.setdefault(engine, {})[metric_name] = round(delta, 6)
    return per_engine


def percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    index = int(round((len(values) - 1) * ratio))
    ordered = sorted(values)
    return ordered[index]


def main() -> int:
    args = parse_args()

    if args.request_count < 1:
        raise SystemExit("--request-count 必须大于 0")
    if args.concurrency < 1:
        raise SystemExit("--concurrency 必须大于 0")

    root_url = derive_root_url(args.server_base_url)
    model_id = discover_model_id(args.server_base_url, args.timeout_seconds)
    _, metrics_before = text_request(
        f"{root_url}/metrics",
        timeout_seconds=args.timeout_seconds,
    )

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = [
            executor.submit(
                send_one_completion,
                server_base_url=args.server_base_url,
                model_id=model_id,
                prompt_prefix=args.prompt_prefix,
                request_index=request_index,
                max_tokens=args.max_tokens,
                temperature=args.temperature,
                timeout_seconds=args.timeout_seconds,
            )
            for request_index in range(args.request_count)
        ]
        for future in as_completed(futures):
            results.append(future.result())

    _, metrics_after = text_request(
        f"{root_url}/metrics",
        timeout_seconds=args.timeout_seconds,
    )

    ok_results = [item for item in results if item["ok"]]
    latencies = [item["latency_ms"] for item in ok_results]
    metric_deltas = summarize_metric_deltas(metrics_before, metrics_after)

    summary = {
        "server_base_url": args.server_base_url,
        "model_id": model_id,
        "request_count": args.request_count,
        "concurrency": args.concurrency,
        "success_count": len(ok_results),
        "failure_count": len(results) - len(ok_results),
        "latency_ms": {
            "min": min(latencies) if latencies else None,
            "mean": round(statistics.mean(latencies), 3) if latencies else None,
            "p50": round(percentile(latencies, 0.5), 3) if latencies else None,
            "p95": round(percentile(latencies, 0.95), 3) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
        "engine_metric_deltas": metric_deltas,
        "results": sorted(results, key=lambda item: item["request_index"]),
    }

    output_text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(output_text)

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output_text + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
