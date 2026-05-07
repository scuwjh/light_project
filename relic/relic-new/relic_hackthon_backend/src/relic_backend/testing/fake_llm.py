from __future__ import annotations

from typing import Any

from relic_backend.llm.client import ChatCompletionResult


class FakeLLMClient:
    def complete(
        self,
        *,
        gpt_type: int,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, object] | None = None,
        api_version: str = "v1",
        enable_search: bool | None = None,
    ) -> ChatCompletionResult:
        if api_version == "v2":
            content = (
                '{"title":"青花瓷罐","subtitle":"明代青花瓷典型器","info":"- 文物名称: 青花瓷罐\\n'
                '- 所属时代: 明代\\n- 材质: 瓷\\n- 核心工艺: 青花釉下彩"}'
            )
            return ChatCompletionResult(
                content=content,
                reasoning_content=None,
                raw={"choices": [{"index": 0, "finish_reason": "stop", "message": {"content": content}}]},
            )

        if response_format is not None:
            content = '{"should_continue":true,"next_speaker_id":"relic_002","reason":"宿敌关系强"}'
            return ChatCompletionResult(content=content, reasoning_content=None, raw={"choices": []})

        content = "你好，我是这件文物，很高兴与你交流。"
        return ChatCompletionResult(content=content, reasoning_content=None, raw={"choices": []})
