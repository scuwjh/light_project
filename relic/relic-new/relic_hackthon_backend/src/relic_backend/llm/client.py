from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncGenerator

import httpx

from relic_backend.llm.logger import LLMCallLogger

logger = logging.getLogger(__name__)


class LLMClientError(RuntimeError):
    """Raised when chat completion call fails."""


@dataclass(slots=True)
class ChatCompletionResult:
    content: str
    reasoning_content: str | None
    raw: dict[str, Any]


class CharaboardV1LLMClient:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        app_id: int,
        platform_id: int,
        quality: str | None,
        max_time: int | None,
        timeout: float = 30.0,
        call_logger: LLMCallLogger | None = None,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._app_id = app_id
        self._platform_id = platform_id
        self._quality = quality
        self._max_time = max_time
        self._timeout = timeout
        self._call_logger = call_logger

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
        payload: dict[str, Any] = {
            "gpt_type": gpt_type,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        if enable_search is not None:
            payload["enable_search"] = enable_search

        headers: dict[str, str] = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "x-app-id": str(self._app_id),
            "x-platform-id": str(self._platform_id),
        }
        if self._quality:
            headers["x-quality"] = self._quality
        if self._max_time is not None:
            headers["x-max-time"] = str(self._max_time)

        url = f"{self._base_url}/{api_version}/chat/completions"
        logger.info(
            (
                "llm request start: api_version=%s gpt_type=%s messages=%s max_tokens=%s "
                "temperature=%s has_response_format=%s enable_search=%s"
            ),
            api_version,
            gpt_type,
            len(messages),
            max_tokens,
            temperature,
            response_format is not None,
            enable_search,
        )

        error_msg = None
        result = None

        try:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.post(url, json=payload, headers=headers)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            error_msg = str(exc)
            logger.exception(
                "llm request failed: api_version=%s gpt_type=%s error=%s",
                api_version,
                gpt_type,
                exc,
            )

            # 记录失败的调用
            if self._call_logger is not None:
                self._call_logger.log_call(
                    call_type="complete",
                    gpt_type=gpt_type,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                    api_version=api_version,
                    enable_search=enable_search,
                    response_content="",
                    error=error_msg,
                )

            raise LLMClientError(f"LLM request failed: {exc}") from exc

        try:
            body = response.json()
        except json.JSONDecodeError as exc:
            error_msg = "Invalid JSON response"
            logger.exception("llm response invalid json: api_version=%s gpt_type=%s", api_version, gpt_type)

            # 记录失败的调用
            if self._call_logger is not None:
                self._call_logger.log_call(
                    call_type="complete",
                    gpt_type=gpt_type,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                    api_version=api_version,
                    enable_search=enable_search,
                    response_content="",
                    error=error_msg,
                )

            raise LLMClientError("LLM response is not valid JSON") from exc

        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            error_msg = "Missing choices in response"
            logger.error("llm response missing choices: api_version=%s gpt_type=%s", api_version, gpt_type)

            # 记录失败的调用
            if self._call_logger is not None:
                self._call_logger.log_call(
                    call_type="complete",
                    gpt_type=gpt_type,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                    api_version=api_version,
                    enable_search=enable_search,
                    response_content="",
                    raw_response=body,
                    error=error_msg,
                )

            raise LLMClientError("LLM response missing choices")

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            error_msg = "Invalid choice format"
            logger.error("llm response choice invalid: api_version=%s gpt_type=%s", api_version, gpt_type)

            # 记录失败的调用
            if self._call_logger is not None:
                self._call_logger.log_call(
                    call_type="complete",
                    gpt_type=gpt_type,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                    api_version=api_version,
                    enable_search=enable_search,
                    response_content="",
                    raw_response=body,
                    error=error_msg,
                )

            raise LLMClientError("LLM response choice format invalid")

        message = first_choice.get("message")
        if not isinstance(message, dict):
            error_msg = "Missing message in choice"
            logger.error("llm response message missing: api_version=%s gpt_type=%s", api_version, gpt_type)

            # 记录失败的调用
            if self._call_logger is not None:
                self._call_logger.log_call(
                    call_type="complete",
                    gpt_type=gpt_type,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                    api_version=api_version,
                    enable_search=enable_search,
                    response_content="",
                    raw_response=body,
                    error=error_msg,
                )

            raise LLMClientError("LLM response message missing")

        content = message.get("content")
        if content is None:
            content = ""
        if not isinstance(content, str):
            content = str(content)

        reasoning_content = message.get("reasoning_content")
        if reasoning_content is not None and not isinstance(reasoning_content, str):
            reasoning_content = str(reasoning_content)

        finish_reason = first_choice.get("finish_reason")
        logger.info(
            "llm request success: api_version=%s gpt_type=%s finish_reason=%s content_len=%s reasoning_len=%s",
            api_version,
            gpt_type,
            finish_reason,
            len(content),
            len(reasoning_content) if reasoning_content else 0,
        )

        result = ChatCompletionResult(
            content=content,
            reasoning_content=reasoning_content,
            raw=body,
        )

        # 记录成功的调用
        if self._call_logger is not None:
            self._call_logger.log_call(
                call_type="complete",
                gpt_type=gpt_type,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                api_version=api_version,
                enable_search=enable_search,
                response_content=content,
                reasoning_content=reasoning_content,
                raw_response=body,
            )

        return result

    async def stream_complete(
        self,
        *,
        gpt_type: int,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, object] | None = None,
        api_version: str = "v1",
        enable_search: bool | None = None,
    ) -> AsyncGenerator[tuple[str, bool], None]:
        """流式调用 LLM，返回 (content_chunk, is_final) 元组

        Args:
            gpt_type: 模型类型
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大 token 数
            response_format: 响应格式
            api_version: API 版本
            enable_search: 是否启用搜索

        Yields:
            (content_chunk, is_final): 内容片段和是否为最后一个片段
        """
        payload: dict[str, Any] = {
            "gpt_type": gpt_type,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        if enable_search is not None:
            payload["enable_search"] = enable_search

        headers: dict[str, str] = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "x-app-id": str(self._app_id),
            "x-platform-id": str(self._platform_id),
        }
        if self._quality:
            headers["x-quality"] = self._quality
        if self._max_time is not None:
            headers["x-max-time"] = str(self._max_time)

        url = f"{self._base_url}/{api_version}/chat/completions"
        logger.info(
            (
                "llm stream request start: api_version=%s gpt_type=%s messages=%s max_tokens=%s "
                "temperature=%s has_response_format=%s enable_search=%s"
            ),
            api_version,
            gpt_type,
            len(messages),
            max_tokens,
            temperature,
            response_format is not None,
            enable_search,
        )

        accumulated_content = ""
        error_msg = None

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                async with client.stream("POST", url, json=payload, headers=headers) as response:
                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        line = line.strip()
                        if not line:
                            continue

                        # SSE 格式: data: {"choices":[{"delta":{"content":"..."}}]}
                        if line.startswith("data: "):
                            data_str = line[6:]  # 去掉 "data: " 前缀
                            if data_str == "[DONE]":
                                logger.info(
                                    "llm stream request done: api_version=%s gpt_type=%s accumulated_len=%s",
                                    api_version,
                                    gpt_type,
                                    len(accumulated_content),
                                )

                                # 记录成功的流式调用
                                if self._call_logger is not None:
                                    self._call_logger.log_call(
                                        call_type="stream_complete",
                                        gpt_type=gpt_type,
                                        messages=messages,
                                        temperature=temperature,
                                        max_tokens=max_tokens,
                                        response_format=response_format,
                                        api_version=api_version,
                                        enable_search=enable_search,
                                        response_content=accumulated_content,
                                    )

                                yield "", True
                                return

                            try:
                                data = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue

                            choices = data.get("choices", [])
                            if not choices:
                                continue

                            first_choice = choices[0]
                            if not isinstance(first_choice, dict):
                                continue

                            delta = first_choice.get("delta", {})
                            if not isinstance(delta, dict):
                                continue

                            content = delta.get("content")
                            if not content:
                                continue

                            accumulated_content += content
                            yield content, False

                    # 流结束
                    logger.info(
                        "llm stream request finished: api_version=%s gpt_type=%s accumulated_len=%s",
                        api_version,
                        gpt_type,
                        len(accumulated_content),
                    )

                    # 记录成功的流式调用
                    if self._call_logger is not None:
                        self._call_logger.log_call(
                            call_type="stream_complete",
                            gpt_type=gpt_type,
                            messages=messages,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            response_format=response_format,
                            api_version=api_version,
                            enable_search=enable_search,
                            response_content=accumulated_content,
                        )

                    yield "", True

        except httpx.HTTPError as exc:
            error_msg = str(exc)
            logger.exception(
                "llm stream request failed: api_version=%s gpt_type=%s error=%s",
                api_version,
                gpt_type,
                exc,
            )

            # 记录失败的流式调用
            if self._call_logger is not None:
                self._call_logger.log_call(
                    call_type="stream_complete",
                    gpt_type=gpt_type,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                    api_version=api_version,
                    enable_search=enable_search,
                    response_content=accumulated_content,
                    error=error_msg,
                )

            raise LLMClientError(f"LLM stream request failed: {exc}") from exc
