from __future__ import annotations

from src.memory_simulator.memory_state import MemoryState


def test_memory_state_apply_actions_updates_deletes_and_adds() -> None:
    state = MemoryState()
    state.add_initial_memory(memory_id="m1", text="Likes cheese pizza", embedding=[1.0, 0.0], round_index=1)
    state.add_initial_memory(memory_id="m2", text="Lives in Shanghai", embedding=[0.0, 1.0], round_index=1)

    state.apply_actions(
        [
            {"event": "UPDATE", "id": "m1", "text": "Likes cheese and chicken pizza", "old_memory": "Likes cheese pizza"},
            {"event": "DELETE", "id": "m2", "text": "Lives in Shanghai"},
            {"event": "ADD", "text": "Has a dog"},
            {"event": "NONE", "id": "m1", "text": "Likes cheese and chicken pizza"},
        ],
        embeddings_by_text={
            "Likes cheese and chicken pizza": [0.9, 0.1],
            "Has a dog": [0.2, 0.8],
        },
        round_index=2,
    )

    active_memories = state.list_active_memories()
    assert [item["text"] for item in active_memories] == ["Likes cheese and chicken pizza", "Has a dog"]
    assert len(state.history) == 4
    assert any(item["event"] == "DELETE" for item in state.history)
