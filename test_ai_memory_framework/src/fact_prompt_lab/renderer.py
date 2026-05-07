from __future__ import annotations

from typing import Any


SUPPORTED_ROLES = {"system", "user", "assistant"}


def render_official_messages(messages: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for message in messages:
        role = str(message.get("role", "")).strip()
        if role not in SUPPORTED_ROLES:
            continue
        content = str(message.get("content", ""))
        lines.append(f"{role}: {content}")
    if not lines:
        return ""
    return "\n".join(lines) + "\n"
