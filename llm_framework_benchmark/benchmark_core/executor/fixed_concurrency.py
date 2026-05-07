import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import TypeVar


T = TypeVar("T")
R = TypeVar("R")


def build_fixed_concurrency_batches(
    items: Sequence[T], concurrency: int
) -> list[list[T]]:
    if concurrency <= 0:
        raise ValueError("concurrency must be positive")
    return [
        list(items[index : index + concurrency])
        for index in range(0, len(items), concurrency)
    ]


async def run_fixed_concurrency(
    items: Sequence[T],
    concurrency: int,
    runner: Callable[[T], Awaitable[R]],
    on_progress: Callable[[int, int], None] | None = None,
) -> list[R]:
    semaphore = asyncio.Semaphore(concurrency)
    results: list[R | None] = [None] * len(items)
    completed = 0
    total = len(items)

    async def _run(index: int, item: T) -> None:
        nonlocal completed
        async with semaphore:
            results[index] = await runner(item)
        completed += 1
        if on_progress is not None:
            on_progress(completed, total)

    await asyncio.gather(*[_run(index, item) for index, item in enumerate(items)])
    return [result for result in results if result is not None]
