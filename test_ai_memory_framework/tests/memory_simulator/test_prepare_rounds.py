from __future__ import annotations

from src.memory_simulator.prepare_rounds import build_simulation_cases_from_prepared_bundle


def test_build_simulation_cases_from_prepared_bundle_splits_window_10_rounds() -> None:
    bundle = {
        "cases": [
            {
                "conversation_id": "conv-1",
                "source_row_index": 1,
                "train_turns": [{"role": "user" if index % 2 == 0 else "assistant", "content": f"msg-{index}"} for index in range(12)],
            }
        ]
    }

    cases = build_simulation_cases_from_prepared_bundle(bundle, max_cases=None, max_rounds=None)

    assert len(cases) == 1
    assert len(cases[0].rounds) == 2
    assert [len(item.messages) for item in cases[0].rounds] == [10, 2]
    assert [item.round_index for item in cases[0].rounds] == [1, 2]


def test_build_simulation_cases_from_prepared_bundle_max_size_limits_conversation_count() -> None:
    bundle = {
        "cases": [
            {
                "conversation_id": "conv-1",
                "source_row_index": 1,
                "train_turns": [{"role": "user", "content": "u1"}],
            },
            {
                "conversation_id": "conv-2",
                "source_row_index": 2,
                "train_turns": [{"role": "user", "content": "u2"}],
            },
        ]
    }

    cases = build_simulation_cases_from_prepared_bundle(bundle, max_cases=1, max_rounds=None)

    assert len(cases) == 1
    assert cases[0].conversation_id == "conv-1"
