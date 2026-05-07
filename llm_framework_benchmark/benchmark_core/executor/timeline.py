import asyncio
import time

from benchmark_core.plan.models import PlannedRequest


def build_timeline_batches(
    planned_requests: list[PlannedRequest],
    batch_size: int,
    interval_ms: int,
) -> list[tuple[int, list[PlannedRequest]]]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    if interval_ms < 0:
        raise ValueError("interval_ms must not be negative")

    batches: list[tuple[int, list[PlannedRequest]]] = []
    for index in range(0, len(planned_requests), batch_size):
        scheduled_at = (index // batch_size) * interval_ms
        batch = planned_requests[index : index + batch_size]
        batches.append((scheduled_at, batch))
    return batches


async def run_timeline(
    planned_requests: list[PlannedRequest],
    batch_size: int,
    interval_ms: int,
    runner,
    on_progress=None,
) -> list:
    started = time.monotonic()
    results: list = []
    timeline_batches = build_timeline_batches(
        planned_requests=planned_requests,
        batch_size=batch_size,
        interval_ms=interval_ms,
    )
    completed = 0
    total = len(planned_requests)

    for scheduled_at, batch in timeline_batches:
        target_offset_seconds = scheduled_at / 1000
        elapsed = time.monotonic() - started
        if elapsed < target_offset_seconds:
            await asyncio.sleep(target_offset_seconds - elapsed)
        batch_results = await asyncio.gather(
            *[runner(item, scheduled_at) for item in batch]
        )
        results.extend(batch_results)
        completed += len(batch_results)
        if on_progress is not None:
            on_progress(completed, total)

    return results
