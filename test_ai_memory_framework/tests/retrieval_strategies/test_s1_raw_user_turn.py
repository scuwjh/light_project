from __future__ import annotations

from src.retrieval_strategies.base import BaseRetrievalStrategy
from src.retrieval_strategies.s1_raw_user_turn import RawUserTurnStrategy


class DummyStrategy(BaseRetrievalStrategy):
    strategy_id = "dummy"
    strategy_version = "v1"

    def supports_role(self, role: str) -> bool:
        return role == "user"

    def build_query_payload(self, query_turn, ctx_window):  # type: ignore[override]
        return {"query_text": query_turn["content"]}


def test_base_strategy_contract() -> None:
    strategy = DummyStrategy()

    assert strategy.strategy_id == "dummy"
    assert strategy.strategy_version == "v1"
    assert strategy.supports_role("user") is True
    assert strategy.build_query_payload({"content": "hello"}, []) == {"query_text": "hello"}


def test_raw_user_turn_strategy_uses_only_current_turn_text() -> None:
    strategy = RawUserTurnStrategy()
    payload = strategy.build_query_payload(
        {"role": "user", "content": "current question"},
        [
            {"role": "user", "content": "old user"},
            {"role": "assistant", "content": "old assistant"},
        ],
    )

    assert strategy.supports_role("user") is True
    assert strategy.supports_role("assistant") is False
    assert payload == {"query_text": "current question"}
