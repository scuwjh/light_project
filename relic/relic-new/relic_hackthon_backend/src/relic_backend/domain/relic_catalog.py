from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RelicProfile:
    relic_id: str
    name: str
    avatar: str
    first_message: str
    personality: str
    topics: tuple[str, ...]
    keywords: tuple[str, ...]
    life_snapshot_url: str | None = None


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    name: str
    command: str
    description: str
    example: str
