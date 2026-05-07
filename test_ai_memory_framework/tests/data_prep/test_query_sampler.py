from __future__ import annotations

from src.data_prep.query_sampler import sample_query_turns


def test_sample_query_turns_is_seed_stable() -> None:
    turns = [{"turn_index": i, "role": "user"} for i in range(10)]

    first = sample_query_turns(turns, ratio=0.3, seed=7)
    second = sample_query_turns(turns, ratio=0.3, seed=7)

    assert first.seed == 7
    assert first.query_turns == second.query_turns


def test_sample_query_turns_filters_by_role() -> None:
    turns = [
        {"turn_index": 0, "role": "user"},
        {"turn_index": 1, "role": "assistant"},
        {"turn_index": 2, "role": "user"},
    ]

    result = sample_query_turns(turns, ratio=1.0, seed=3, allowed_roles=("assistant",))

    assert [turn["role"] for turn in result.query_turns] == ["assistant"]
