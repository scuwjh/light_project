import pytest


def test_fixed_concurrency_scheduler_keeps_window_size():
    from benchmark_core.executor.fixed_concurrency import (
        build_fixed_concurrency_batches,
    )

    batches = build_fixed_concurrency_batches(list(range(5)), concurrency=2)

    assert batches == [[0, 1], [2, 3], [4]]


def test_build_request_payload_uses_profile_values():
    from benchmark_core.executor.client import build_request_payload
    from benchmark_core.plan.models import RequestProfile

    profile = RequestProfile(
        max_tokens=64,
        temperature=1.0,
        top_p=0.9,
        top_k=50,
        min_p=0.05,
        repetition_penalty=1.0,
        stop=["<|im_end|>"],
        stream=False,
        skip_special_tokens=False,
    )

    payload = build_request_payload(profile, prompt="hello")

    assert payload["prompt"] == "hello"
    assert payload["max_tokens"] == 64
    assert payload["stop"] == ["<|im_end|>"]


@pytest.mark.asyncio
async def test_run_fixed_concurrency_reports_progress():
    from benchmark_core.executor.fixed_concurrency import run_fixed_concurrency

    updates: list[tuple[int, int]] = []

    async def runner(item: int) -> int:
        return item * 2

    results = await run_fixed_concurrency(
        items=[1, 2, 3],
        concurrency=2,
        runner=runner,
        on_progress=lambda completed, total: updates.append((completed, total)),
    )

    assert results == [2, 4, 6]
    assert updates == [(1, 3), (2, 3), (3, 3)]
