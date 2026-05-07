from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseRetrievalStrategy(ABC):
    strategy_id: str
    strategy_version: str = "v1"

    @abstractmethod
    def supports_role(self, role: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def build_query_payload(self, query_turn: dict[str, Any], ctx_window: list[dict[str, Any]]) -> dict[str, Any]:
        raise NotImplementedError
