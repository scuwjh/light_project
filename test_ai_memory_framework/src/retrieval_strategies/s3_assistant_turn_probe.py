from __future__ import annotations

from typing import Any

from src.retrieval_strategies.base import BaseRetrievalStrategy


class AssistantTurnProbeStrategy(BaseRetrievalStrategy):
    strategy_id = "s3_assistant_turn_probe"
    strategy_version = "v1"

    def supports_role(self, role: str) -> bool:
        return role == "assistant"

    def build_query_payload(self, query_turn: dict[str, Any], ctx_window: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "query_text": query_turn["content"],
            "query_role": "assistant",
        }
