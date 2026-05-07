"""LLM monitoring callback handler for detailed observability"""

import logging
import time
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler


class DetailedMonitoringCallback(BaseCallbackHandler):
    """
    详细监控 LLM 调用的 Callback Handler

    记录:
    - Token 使用量 (输入/输出/总计)
    - API 延迟
    - 重试信息
    - 错误详情

    所有日志使用 JSON 结构化格式
    """

    def __init__(self):
        self.call_start_time = {}
        self.total_tokens = 0
        self.logger = logging.getLogger(__name__)

    def on_llm_start(
        self, serialized: dict[str, Any], prompts: list[str], run_id, **kwargs
    ) -> None:
        """LLM 调用开始时记录"""
        self.call_start_time[run_id] = time.time()
        model_name = serialized.get("name", "unknown")
        prompt_length = len(prompts[0]) if prompts else 0

        self.logger.info(
            "LLM call started",
            extra={
                "event": "llm_start",
                "run_id": str(run_id),
                "model": model_name,
                "prompt_chars": prompt_length,
                "prompt": prompts[0] if prompts else "",
            },
        )

    def on_llm_end(self, response, run_id, **kwargs) -> None:
        """LLM 调用结束时记录"""
        elapsed = time.time() - self.call_start_time.get(run_id, 0)

        # 提取 token 使用信息 (优先从 response_metadata 获取)
        token_usage = {}
        completion_tokens_details = {}

        if hasattr(response, 'response_metadata') and response.response_metadata:
            token_usage = response.response_metadata.get("token_usage", {})
            completion_tokens_details = token_usage.get("completion_tokens_details", {})

        prompt_tokens = token_usage.get("prompt_tokens", 0)
        completion_tokens = token_usage.get("completion_tokens", 0)
        total_tokens = token_usage.get("total_tokens", 0)
        reasoning_tokens = completion_tokens_details.get("reasoning_tokens", 0)

        self.total_tokens += total_tokens

        # 提取响应内容
        response_text = response.content if hasattr(response, 'content') else ""

        self.logger.info(
            "LLM call completed",
            extra={
                "event": "llm_end",
                "run_id": str(run_id),
                "latency_seconds": round(elapsed, 3),
                "tokens_input": prompt_tokens,
                "tokens_output": completion_tokens,
                "tokens_total": total_tokens,
                "tokens_reasoning": reasoning_tokens,
                "cumulative_tokens": self.total_tokens,
                "response": response_text,
                "response_length": len(response_text),
            },
        )

    def on_llm_error(self, error: Exception, run_id, **kwargs) -> None:
        """LLM 调用出错时记录"""
        elapsed = time.time() - self.call_start_time.get(run_id, 0)
        error_type = type(error).__name__

        import traceback

        self.logger.error(
            "LLM call failed",
            extra={
                "event": "llm_error",
                "run_id": str(run_id),
                "elapsed_seconds": round(elapsed, 3),
                "error_type": error_type,
                "error_message": str(error),
                "traceback": traceback.format_exc(),
            },
        )

    def on_retry(self, retry_state, run_id, **kwargs) -> None:
        """重试时记录"""
        attempt = (
            retry_state.attempt_number
            if hasattr(retry_state, "attempt_number")
            else "unknown"
        )
        reason = "unknown"
        if hasattr(retry_state, "outcome") and retry_state.outcome:
            try:
                reason = str(retry_state.outcome.exception())
            except Exception:
                reason = str(retry_state.outcome)

        self.logger.warning(
            "LLM call retry",
            extra={
                "event": "llm_retry",
                "run_id": str(run_id),
                "attempt": attempt,
                "reason": reason[:500],  # 限制长度避免日志过大
            },
        )
