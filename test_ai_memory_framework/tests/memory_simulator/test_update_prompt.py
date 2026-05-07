from __future__ import annotations

from src.memory_simulator.update_prompt import build_update_memory_prompt


def test_build_update_memory_prompt_wraps_custom_prompt_with_json_contract() -> None:
    prompt = build_update_memory_prompt(
        retrieved_old_memories=[{"id": "0", "text": "Name is John"}],
        new_facts=["Lives in Shanghai"],
        custom_update_prompt="CUSTOM_UPDATE_PROMPT",
    )

    assert "CUSTOM_UPDATE_PROMPT" in prompt
    assert "Below is the current content of my memory" in prompt
    assert "The new retrieved facts are mentioned in the triple backticks." in prompt
    assert '"memory"' in prompt
    assert 'Must be "ADD", "UPDATE", "DELETE", or "NONE"' in prompt
    assert "Do not return anything except the JSON format." in prompt


def test_build_update_memory_prompt_handles_empty_memory() -> None:
    prompt = build_update_memory_prompt(
        retrieved_old_memories=[],
        new_facts=["Likes jazz"],
        custom_update_prompt="CUSTOM_UPDATE_PROMPT",
    )

    assert "Current memory is empty." in prompt
    assert "Likes jazz" in prompt
