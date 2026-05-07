from __future__ import annotations

from src.data_prep.turns import merge_consecutive_messages


def test_merge_consecutive_messages_merges_same_role_messages() -> None:
    raw = [
        {"idx": 1, "role": "user", "content": "a"},
        {"idx": 2, "role": "user", "content": "b"},
        {"idx": 3, "role": "assistant", "content": "c"},
    ]

    turns = merge_consecutive_messages(raw)

    assert len(turns) == 2
    assert turns[0]["content"] == "a\n\nb"
    assert turns[0]["end_idx"] == 2
