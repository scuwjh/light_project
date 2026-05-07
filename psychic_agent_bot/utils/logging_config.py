"""JSON structured logging configuration with request ID tracking"""

import logging
import logging.handlers
import os
import sys
import uuid
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

from pythonjsonlogger import jsonlogger

# 请求 ID 上下文变量 (异步安全)
request_id_ctx: ContextVar[str] = ContextVar("request_id", default="system")

# 日志目录配置
LOG_DIR = Path("/data/shi/repos/psychic_agent_bot/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)


def get_request_id() -> str:
    """获取当前请求 ID"""
    return request_id_ctx.get()


def set_request_id(request_id: str = None) -> str:
    """
    设置当前请求 ID

    Args:
        request_id: 自定义请求 ID,如果为 None 则自动生成

    Returns:
        设置的请求 ID
    """
    if request_id is None:
        request_id = str(uuid.uuid4())[:8]
    request_id_ctx.set(request_id)
    return request_id


class RequestIdFilter(logging.Filter):
    """自动注入 request_id 到日志记录"""

    def filter(self, record):
        record.request_id = get_request_id()
        return True


def setup_json_logging(level=logging.INFO):
    """
    配置 JSON 格式的结构化日志 + request_id 追踪

    Args:
        level: 日志级别,默认 INFO

    Returns:
        配置好的 logger 实例
    """
    logger = logging.getLogger()
    logger.setLevel(level)

    # 清除现有 handlers,避免重复
    logger.handlers.clear()

    # JSON 格式化器
    formatter = jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s",
        timestamp=True,
    )

    # 文件处理器 - 按日期分割 (每天午夜轮转)
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = LOG_DIR / f"api.{today}.log"
    file_handler = logging.handlers.TimedRotatingFileHandler(
        filename=log_file,
        when="midnight",
        interval=1,
        backupCount=7,  # 保留最近 7 天
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(RequestIdFilter())
    logger.addHandler(file_handler)

    # 同时输出到 stdout (便于调试)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(RequestIdFilter())
    logger.addHandler(stream_handler)

    return logger
