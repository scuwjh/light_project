from __future__ import annotations

from src.data_prep.splitter import split_turns


def test_split_turns_uses_fixed_900_100_when_turns_ge_1000() -> None:
    turns = [{"turn_index": i} for i in range(1000)]

    result = split_turns(turns)

    assert result.split_mode == "fixed_900_100"
    assert len(result.train_turns) == 900
    assert len(result.retrieval_pool_turns) == 100


def test_split_turns_uses_adaptive_ratio_when_turns_lt_1000() -> None:
    turns = [{"turn_index": i} for i in range(500)]

    result = split_turns(turns)

    assert result.split_mode == "adaptive_ratio"
    assert len(result.train_turns) == 400
    assert len(result.retrieval_pool_turns) == 100
