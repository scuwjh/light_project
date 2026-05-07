from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class SplitResult:
    split_mode: str
    train_turns: list[dict[str, Any]]
    retrieval_pool_turns: list[dict[str, Any]]


def split_turns(
    turns: list[dict[str, Any]],
    fixed_train: int = 900,
    fixed_eval: int = 100,
    adaptive_ratio: float = 0.8,
) -> SplitResult:
    if len(turns) >= fixed_train + fixed_eval:
        return SplitResult(
            split_mode="fixed_900_100",
            train_turns=list(turns[:fixed_train]),
            retrieval_pool_turns=list(turns[fixed_train : fixed_train + fixed_eval]),
        )

    split_index = int(len(turns) * adaptive_ratio)
    return SplitResult(
        split_mode="adaptive_ratio",
        train_turns=list(turns[:split_index]),
        retrieval_pool_turns=list(turns[split_index:]),
    )
