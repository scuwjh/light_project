from __future__ import annotations

import logging
from contextvars import ContextVar
from pathlib import Path

from .multi_process_logger import MultiProcessRotatingFileHandler

order_id_ctx_var: ContextVar[str] = ContextVar("order_id", default="System")


def get_order_id() -> str:
    return order_id_ctx_var.get()


class OrderIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.order_id = get_order_id()
        return True


def _parse_log_level(raw: int | str | None, default: int) -> int:
    if raw is None:
        return default
    if isinstance(raw, int):
        return raw
    cleaned = raw.strip()
    if cleaned == "":
        return default
    return int(cleaned)


def init(
    conf: object | None,
    logger: logging.Logger | None = None,
    console_log_level: int | str | None = None,
) -> logging.Logger:
    log_format = "%(asctime)s [%(order_id)s] %(levelname)s [%(module)s:%(lineno)d] %(message)s"
    filename = "./log/log"
    level = logging.INFO

    if conf is not None:
        log_format = getattr(conf, "format", None) or log_format
        filename = getattr(conf, "filename", None) or filename
        level = _parse_log_level(getattr(conf, "level", None), default=level)
        conf_console_level = _parse_log_level(
            getattr(conf, "console_log_level", None),
            default=-1,
        )
        if conf_console_level >= 0:
            console_log_level = conf_console_level

    log_path = Path(filename)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    target_logger = logger if logger is not None else logging.getLogger()
    target_logger.setLevel(level)
    formatter = logging.Formatter(log_format)

    file_handler = MultiProcessRotatingFileHandler(filename=str(log_path), when="midnight")
    file_handler.addFilter(OrderIdFilter())
    file_handler.setFormatter(formatter)
    target_logger.addHandler(file_handler)

    if console_log_level is not None:
        stream_handler = logging.StreamHandler()
        stream_handler.addFilter(OrderIdFilter())
        stream_handler.setFormatter(formatter)
        stream_handler.setLevel(_parse_log_level(console_log_level, default=logging.INFO))
        target_logger.addHandler(stream_handler)

    return target_logger

