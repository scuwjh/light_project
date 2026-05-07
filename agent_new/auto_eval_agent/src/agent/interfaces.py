"""
LLM interfaces for dependency injection and testing.

Provides abstract interfaces that can be mocked for testing.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from langchain_openai import ChatOpenAI


@dataclass
class JudgeOutput:
    """Unified judge output structure."""
    prompt_key: str
    content_type: str  # "json" | "text"
    content: str | dict[str, Any]


class LLMClient(ABC):
    """Abstract interface for LLM clients."""

    @abstractmethod
    def invoke(self, messages: list[tuple[str, str]]) -> Any:
        """Invoke the LLM with messages."""
        pass

    @abstractmethod
    def with_structured_output(self, schema: type, method: str) -> Any:
        """Return a structured output callable."""
        pass


class OpenAIClientAdapter(LLMClient):
    """Adapter for LangChain's ChatOpenAI."""

    def __init__(self, client: ChatOpenAI):
        self._client = client

    def invoke(self, messages: list[tuple[str, str]]) -> Any:
        return self._client.invoke(messages)

    def with_structured_output(self, schema: type, method: str) -> Any:
        return self._client.with_structured_output(schema, method=method)


def create_judge_client(api_base: str, api_key: str, model: str, temperature: float = 0.0) -> ChatOpenAI:
    """Create a judge LLM client."""
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr

    return ChatOpenAI(
        model=model,
        api_key=SecretStr(api_key),
        base_url=api_base,
        temperature=temperature,
    )


def create_review_client(api_base: str, api_key: str, model: str, temperature: float = 0.0) -> ChatOpenAI:
    """Create a review LLM client."""
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr

    return ChatOpenAI(
        model=model,
        api_key=SecretStr(api_key),
        base_url=api_base,
        temperature=temperature,
    )
