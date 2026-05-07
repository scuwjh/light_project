from __future__ import annotations

from src.experiment_protocol.ids import (
    build_conversation_id,
    build_experiment_unit,
    build_turn_id,
)


def test_stable_ids_are_deterministic() -> None:
    assert build_conversation_id("user-42", "pair-9") == build_conversation_id("user-42", "pair-9")
    assert build_turn_id("conv-1", 7) == build_turn_id("conv-1", 7)
    assert build_experiment_unit("mem0", "gpt-4o-mini", "user_only") == "mem0__gpt-4o-mini__user_only"
