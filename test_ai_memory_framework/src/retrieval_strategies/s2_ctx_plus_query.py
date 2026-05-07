from __future__ import annotations

from typing import Any

from src.retrieval_strategies.base import BaseRetrievalStrategy


class ContextPlusQueryStrategy(BaseRetrievalStrategy):
    strategy_id = "s2_ctx_plus_query"
    strategy_version = "v1"

    def supports_role(self, role: str) -> bool:
        return role == "user"

    def build_query_payload(self, query_turn: dict[str, Any], ctx_window: list[dict[str, Any]]) -> dict[str, Any]:
        ctx_lines = [f"[{turn['role']}] {turn['content']}" for turn in ctx_window]
        parts = [
            "CTX:",
            *ctx_lines,
            "",
            "QUERY:",
            f"[{query_turn['role']}] {query_turn['content']}",
        ]
        return {"query_text": "\n".join(parts).strip()}
