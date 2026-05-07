import pytest


def test_group_requests_by_scheduled_at():
    from benchmark_core.executor.timeline import build_timeline_batches
    from benchmark_core.plan.models import PlannedRequest

    requests = [
        PlannedRequest(
            request_id="req_001",
            profile_id="default",
            data_id="data_001",
            prompt="a",
        ),
        PlannedRequest(
            request_id="req_002",
            profile_id="default",
            data_id="data_002",
            prompt="b",
        ),
        PlannedRequest(
            request_id="req_003",
            profile_id="default",
            data_id="data_003",
            prompt="c",
        ),
    ]

    grouped = build_timeline_batches(
        planned_requests=requests,
        batch_size=2,
        interval_ms=1000,
    )

    assert grouped == [
        (0, requests[:2]),
        (1000, requests[2:]),
    ]


@pytest.mark.asyncio
async def test_run_timeline_reports_progress():
    from benchmark_core.executor.timeline import run_timeline
    from benchmark_core.plan.models import PlannedRequest

    planned_requests = [
        PlannedRequest(
            request_id="req_001",
            profile_id="default",
            data_id="data_001",
            prompt="a",
        ),
        PlannedRequest(
            request_id="req_002",
            profile_id="default",
            data_id="data_002",
            prompt="b",
        ),
        PlannedRequest(
            request_id="req_003",
            profile_id="default",
            data_id="data_003",
            prompt="c",
        ),
    ]
    updates: list[tuple[int, int]] = []

    async def runner(item: PlannedRequest, scheduled_at: int) -> str:
        assert scheduled_at in {0, 1}
        return item.request_id

    results = await run_timeline(
        planned_requests=planned_requests,
        batch_size=2,
        interval_ms=1,
        runner=runner,
        on_progress=lambda completed, total: updates.append((completed, total)),
    )

    assert results == ["req_001", "req_002", "req_003"]
    assert updates == [(2, 3), (3, 3)]
