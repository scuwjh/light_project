from __future__ import annotations

from src.fact_prompt_lab.prepare_cases import build_fact_cases_from_prepared_bundle


def test_build_fact_cases_from_prepared_bundle_supports_pair_slice() -> None:
    bundle = {
        "cases": [
            {
                "conversation_id": "conv-1",
                "source_row_index": 1,
                "train_turns": [
                    {"role": "user", "content": "I live in Shanghai", "turn_index": 0},
                    {"role": "assistant", "content": "Nice city", "turn_index": 1},
                    {"role": "user", "content": "I like jazz", "turn_index": 2},
                    {"role": "assistant", "content": "Noted", "turn_index": 3},
                ],
            }
        ]
    }

    fact_cases = build_fact_cases_from_prepared_bundle(bundle, ingest_mode="pair_slice")

    assert len(fact_cases) == 2
    assert fact_cases[0].case_id == "conv-1__chunk_001"
    assert fact_cases[0].conversation_id == "conv-1"
    assert fact_cases[0].messages == [
        {"role": "user", "content": "I live in Shanghai"},
        {"role": "assistant", "content": "Nice city"},
    ]
    assert fact_cases[0].input_text == "user: I live in Shanghai\nassistant: Nice city\n"


def test_build_fact_cases_from_prepared_bundle_supports_window_10() -> None:
    train_turns = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": f"turn-{index}", "turn_index": index}
        for index in range(12)
    ]
    bundle = {"cases": [{"conversation_id": "conv-2", "source_row_index": 2, "train_turns": train_turns}]}

    fact_cases = build_fact_cases_from_prepared_bundle(bundle, ingest_mode="window_10")

    assert len(fact_cases) == 2
    assert len(fact_cases[0].messages) == 10
    assert len(fact_cases[1].messages) == 2
