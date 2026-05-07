from __future__ import annotations

from src.retrieval_strategies.s2_ctx_plus_query import ContextPlusQueryStrategy


def test_ctx_plus_query_strategy_contains_ctx_and_current_query() -> None:
    strategy = ContextPlusQueryStrategy()

    payload = strategy.build_query_payload(
        {"role": "user", "content": "current question"},
        [
            {"role": "user", "content": "old user"},
            {"role": "assistant", "content": "old assistant"},
        ],
    )

    assert strategy.supports_role("user") is True
    assert strategy.supports_role("assistant") is False
    assert "CTX:" in payload["query_text"]
    assert "[user] old user" in payload["query_text"]
    assert "QUERY:" in payload["query_text"]
    assert "[user] current question" in payload["query_text"]
