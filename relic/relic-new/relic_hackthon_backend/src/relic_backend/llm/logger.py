"""LLM 调用日志记录器

记录所有 LLM 调用的输入输出到 JSONL 文件
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class LLMCallLogger:
    """LLM 调用日志记录器"""

    def __init__(self, log_file_path: str | Path):
        """初始化日志记录器

        Args:
            log_file_path: JSONL 日志文件路径
        """
        self._log_file_path = Path(log_file_path)
        self._log_file_path.parent.mkdir(parents=True, exist_ok=True)
        logger.info("LLMCallLogger initialized: log_file=%s", self._log_file_path)

    def log_call(
        self,
        *,
        call_type: str,
        gpt_type: int,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, object] | None,
        api_version: str,
        enable_search: bool | None,
        response_content: str,
        reasoning_content: str | None = None,
        raw_response: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        """记录一次 LLM 调用

        Args:
            call_type: 调用类型 (complete/stream_complete)
            gpt_type: 模型类型
            messages: 输入消息列表
            temperature: 温度参数
            max_tokens: 最大 token 数
            response_format: 响应格式
            api_version: API 版本
            enable_search: 是否启用搜索
            response_content: 响应内容
            reasoning_content: 推理内容
            raw_response: 原始响应
            error: 错误信息
        """
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "call_type": call_type,
            "request": {
                "gpt_type": gpt_type,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "response_format": response_format,
                "api_version": api_version,
                "enable_search": enable_search,
            },
            "response": {
                "content": response_content,
                "reasoning_content": reasoning_content,
                "raw": raw_response,
            },
            "error": error,
        }

        try:
            with self._log_file_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        except Exception:
            logger.exception("Failed to write LLM call log: log_file=%s", self._log_file_path)
