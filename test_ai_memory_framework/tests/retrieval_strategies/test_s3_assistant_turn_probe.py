from __future__ import annotations

from src.retrieval_strategies.s3_assistant_turn_probe import AssistantTurnProbeStrategy


def test_assistant_turn_probe_strategy_only_supports_assistant_queries() -> None:
    strategy = AssistantTurnProbeStrategy()
    payload = strategy.build_query_payload(
        {"role": "assistant", "content": "assistant probe"},
        [{"role": "user", "content": "ctx"}],
    )

    assert strategy.supports_role("assistant") is True
    assert strategy.supports_role("user") is False
    assert payload["query_text"] == "assistant probe"
    assert payload["query_role"] == "assistant"
