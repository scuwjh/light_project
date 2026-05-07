import time
from datetime import datetime, timezone

import aiohttp

from benchmark_core.executor.models import RequestResult
from benchmark_core.plan.models import PlannedRequest, RequestProfile


def build_request_payload(profile: RequestProfile, prompt: str) -> dict:
    return {
        "prompt": prompt,
        "max_tokens": profile.max_tokens,
        "temperature": profile.temperature,
        "top_p": profile.top_p,
        "top_k": profile.top_k,
        "min_p": profile.min_p,
        "repetition_penalty": profile.repetition_penalty,
        "stop": list(profile.stop),
        "stream": profile.stream,
        "skip_special_tokens": profile.skip_special_tokens,
    }


def extract_output_text(body: dict) -> str | None:
    choices = body.get("choices", [])
    if not choices:
        return None

    first_choice = choices[0]
    if isinstance(first_choice, dict):
        text = first_choice.get("text")
        if text is not None:
            return str(text)
    return None


async def execute_planned_request(
    session: aiohttp.ClientSession,
    server_base_url: str,
    planned_request: PlannedRequest,
    scheduled_at: int,
    profile: RequestProfile,
    timeout_seconds: int,
) -> RequestResult:
    sent_at_dt = datetime.now(timezone.utc)
    started = time.perf_counter()
    payload = build_request_payload(profile, planned_request.prompt)
    ttft = None

    try:
        timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        async with session.post(
            f"{server_base_url}/completions",
            json=payload,
            timeout=timeout,
        ) as response:
            finished_at_dt = datetime.now(timezone.utc)
            latency = time.perf_counter() - started
            body = await response.json()
            usage = body.get("usage", {})

            return RequestResult(
                request_id=planned_request.request_id,
                data_id=planned_request.data_id,
                profile_id=planned_request.profile_id,
                scheduled_at=scheduled_at,
                sent_at=sent_at_dt.isoformat(),
                finished_at=finished_at_dt.isoformat(),
                latency=latency,
                ttft=ttft,
                status_code=response.status,
                success=response.status == 200,
                error_type=None if response.status == 200 else "http_error",
                error_message=None if response.status == 200 else str(body),
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
                response_ref=None,
                output_text=extract_output_text(body),
                raw_response=body,
            )
    except Exception as exc:
        finished_at_dt = datetime.now(timezone.utc)
        latency = time.perf_counter() - started
        return RequestResult(
            request_id=planned_request.request_id,
            data_id=planned_request.data_id,
            profile_id=planned_request.profile_id,
            scheduled_at=scheduled_at,
            sent_at=sent_at_dt.isoformat(),
            finished_at=finished_at_dt.isoformat(),
            latency=latency,
            ttft=ttft,
            status_code=None,
            success=False,
            error_type=type(exc).__name__,
            error_message=str(exc),
            prompt_tokens=0,
            completion_tokens=0,
            response_ref=None,
            output_text=None,
            raw_response=None,
        )
