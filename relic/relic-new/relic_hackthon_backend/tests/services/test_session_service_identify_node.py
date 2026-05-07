from __future__ import annotations

import pytest
from fastapi import HTTPException

from relic_backend.llm.client import ChatCompletionResult
from relic_backend.services.session_service import IDENTIFY_MAX_TOKENS, IdentifyResult, SessionService
from relic_backend.llm.client import ChatCompletionResult


class StubLLMClient:
    def __init__(self, results: list[ChatCompletionResult]):
        self._results = results
        self.calls: list[dict[str, object]] = []

    def complete(
        self,
        *,
        gpt_type: int,
        messages: list[dict[str, object]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, object] | None = None,
        api_version: str = "v1",
    ) -> ChatCompletionResult:
        self.calls.append(
            {
                "gpt_type": gpt_type,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "response_format": response_format,
                "api_version": api_version,
            }
        )
        if not self._results:
            raise AssertionError("No more stubbed LLM results")
        return self._results.pop(0)


def _result(content: str, finish_reason: str = "stop") -> ChatCompletionResult:
    return ChatCompletionResult(
        content=content,
        reasoning_content=None,
        raw={
            "choices": [
                {
                    "index": 0,
                    "finish_reason": finish_reason,
                    "message": {"content": content},
                }
            ]
        },
    )


def _build_service(llm_client: StubLLMClient | None, identify_gpt_type: int | None = 8102) -> SessionService:
    return SessionService(
        session_repo=object(),
        catalog_repo=object(),
        llm_client=llm_client,
        identify_gpt_type=identify_gpt_type,
    )


def test_run_identify_node_returns_identify_result() -> None:
    llm_client = StubLLMClient(
        [
            _result(
                '{"title":"越王勾践剑","subtitle":"春秋青铜名剑","info":"- 材质: 青铜\\n- 工艺: 复合铸造"}',
                finish_reason="stop",
            )
        ]
    )
    service = _build_service(llm_client)

    result = service._run_identify_node(
        image_base64="data:image/png;base64,dGVzdA==",
        image_url=None,
    )

    assert isinstance(result, IdentifyResult)
    assert result.title == "越王勾践剑"
    assert result.subtitle == "春秋青铜名剑"
    assert "材质" in result.info
    assert len(llm_client.calls) == 1
    assert llm_client.calls[0]["max_tokens"] == IDENTIFY_MAX_TOKENS
    assert llm_client.calls[0]["api_version"] == "v2"
    assert llm_client.calls[0]["response_format"] is not None


def test_run_identify_node_continues_when_length_truncated() -> None:
    llm_client = StubLLMClient(
        [
            _result('{"title":"吴王夫差矛","subtitle":"吴越争霸兵器",', finish_reason="length"),
            _result('"info":"- 材质: 青铜\\n- 纹饰: 菱形暗纹"}', finish_reason="stop"),
        ]
    )
    service = _build_service(llm_client)

    result = service._run_identify_node(
        image_base64="data:image/png;base64,dGVzdA==",
        image_url=None,
    )

    assert result.title == "吴王夫差矛"
    assert result.subtitle == "吴越争霸兵器"
    assert "菱形暗纹" in result.info
    assert len(llm_client.calls) == 2


def test_run_identify_node_raises_when_json_invalid() -> None:
    llm_client = StubLLMClient([_result("not-a-json", finish_reason="stop")])
    service = _build_service(llm_client)

    with pytest.raises(HTTPException) as exc_info:
        service._run_identify_node(
            image_base64="data:image/png;base64,dGVzdA==",
            image_url=None,
        )

    assert exc_info.value.status_code == 502
    assert "invalid JSON" in str(exc_info.value.detail)


def test_run_identify_node_raises_when_model_not_configured() -> None:
    service = _build_service(llm_client=None)

    with pytest.raises(HTTPException) as exc_info:
        service._run_identify_node(
            image_base64="data:image/png;base64,dGVzdA==",
            image_url=None,
        )

    assert exc_info.value.status_code == 503
