from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class QuerySampleResult:
    seed: int
    ratio: float
    query_turns: list[dict[str, Any]]


def sample_query_turns(
    turns: list[dict[str, Any]],
    ratio: float,
    seed: int,
    allowed_roles: tuple[str, ...] = ("user",),
) -> QuerySampleResult:
    eligible = [turn for turn in turns if turn.get("role") in allowed_roles]
    if not eligible or ratio <= 0:
        return QuerySampleResult(seed=seed, ratio=ratio, query_turns=[])

    sample_size = min(len(eligible), max(1, math.floor(len(eligible) * ratio)))
    indices = sorted(random.Random(seed).sample(range(len(eligible)), sample_size))
    return QuerySampleResult(
        seed=seed,
        ratio=ratio,
        query_turns=[eligible[index] for index in indices],
    )
