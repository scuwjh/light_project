from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from relic_backend.pyutil.log.log import OrderIdFilter, init, order_id_ctx_var
from relic_backend.pyutil.log.multi_process_logger import MultiProcessRotatingFileHandler
from relic_backend.pyutil.log.timer import Timer


def test_order_id_filter_injects_context_value() -> None:
    token = order_id_ctx_var.set("order-123")
    try:
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=10,
            msg="hello",
            args=(),
            exc_info=None,
        )
        assert OrderIdFilter().filter(record) is True
        assert record.order_id == "order-123"
    finally:
        order_id_ctx_var.reset(token)


def test_init_configures_file_and_console_handlers(tmp_path: Path) -> None:
    logger = logging.Logger(name="test_logger")
    conf = SimpleNamespace(
        format="%(asctime)s [%(order_id)s] %(levelname)s %(message)s",
        filename=str(tmp_path / "app.log"),
        level=str(logging.DEBUG),
        console_log_level=str(logging.ERROR),
    )

    init(conf=conf, logger=logger)

    assert logger.level == logging.DEBUG
    file_handlers = [
        handler
        for handler in logger.handlers
        if isinstance(handler, MultiProcessRotatingFileHandler)
    ]
    assert len(file_handlers) == 1
    assert (tmp_path / "app.log").exists()

    console_handlers = [
        handler
        for handler in logger.handlers
        if isinstance(handler, logging.StreamHandler)
        and not isinstance(handler, logging.FileHandler)
    ]
    assert len(console_handlers) == 1
    assert console_handlers[0].level == logging.ERROR


def test_timer_logs_elapsed_time(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("timer_logger")
    caplog.set_level(logging.INFO, logger=logger.name)

    with Timer("task-a", logger=logger):
        pass

    assert any("task-a cost:" in message for message in caplog.messages)
