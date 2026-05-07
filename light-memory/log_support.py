import functools
import logging
from contextvars import ContextVar
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from config import conf, resolve_conf_path


log_id_ctx_var: ContextVar[str] = ContextVar("log_id", default="system")


def get_log_id() -> str:
    return log_id_ctx_var.get()


class LogIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.log_id = get_log_id()
        return True


def build_default_log_id(req, default_log_id: str | None = None) -> str:
    if req is None:
        return default_log_id or "system"

    current_log_id = getattr(req, "log_id", None)
    if current_log_id not in (None, ""):
        return current_log_id

    parts = []
    for field_name in ["user_id", "assistant_id", "group_id"]:
        value = getattr(req, field_name, None)
        if value not in (None, ""):
            parts.append(str(value))

    if parts:
        return "|".join(parts)
    return default_log_id or "system"


def bind_log_id(default_log_id: str | None = None):
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            req = kwargs.get("req")
            if req is None:
                for arg in args:
                    if hasattr(arg, "log_id"):
                        req = arg
                        break

            log_id = build_default_log_id(req, default_log_id=default_log_id)
            if req is not None:
                req.log_id = log_id

            token = log_id_ctx_var.set(log_id)
            try:
                return await func(*args, **kwargs)
            finally:
                log_id_ctx_var.reset(token)

        return wrapper

    return decorator


def setup_logging() -> None:
    log_dir = resolve_conf_path(getattr(conf.server, "log_dir", None))
    log_level = str(conf.server.log_level).upper()
    log_format = "%(asctime)s [%(log_id)s] %(levelname)s [%(name)s] %(message)s"

    handlers: list[logging.Handler] = []
    stream_handler = logging.StreamHandler()
    stream_handler.addFilter(LogIdFilter())
    stream_handler.setFormatter(logging.Formatter(log_format))
    handlers.append(stream_handler)

    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = TimedRotatingFileHandler(
            filename=Path(log_dir) / "server.log",
            when="midnight",
            interval=1,
            backupCount=30,
            encoding="utf-8",
        )
        file_handler.addFilter(LogIdFilter())
        file_handler.setFormatter(logging.Formatter(log_format))
        handlers.append(file_handler)

    logging.basicConfig(level=log_level, handlers=handlers, force=True)

    for logger_name in ["uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"]:
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
