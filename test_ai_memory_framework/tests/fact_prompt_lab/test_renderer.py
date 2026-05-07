from __future__ import annotations

from src.fact_prompt_lab.renderer import render_official_messages


def test_render_official_messages_keeps_role_prefix_and_order() -> None:
    rendered = render_official_messages(
        [
            {"role": "system", "content": "You are helpful."},
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
        ]
    )

    assert rendered == "system: You are helpful.\nuser: Hello\nassistant: Hi there\n"
