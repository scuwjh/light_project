import os
import time
import uuid
import logging
import json
from datetime import datetime

from contextvars import ContextVar
from .multi_process_logger import MultiProcessRotatingFileHandler

_request_id_ctx_var: ContextVar[str] = ContextVar(
    "request_id", default=f"{uuid.uuid4()}"
)


def get_request_id():
    return _request_id_ctx_var.get()


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = get_request_id()
        return True


class StructuredLogRecord(logging.LogRecord):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.extra_data = {}  # 用于存储额外的结构化数据


import os
import logging
from contextvars import ContextVar
from .multi_process_logger import MultiProcessRotatingFileHandler

from rich.logging import RichHandler

order_id_ctx_var: ContextVar[str] = ContextVar("order_id", default="System")

def get_order_id():
    return order_id_ctx_var.get()

class OrderIdFilter(logging.Filter):
    def filter(self, record):
        record.order_id = get_order_id()
        return True

def init(conf, logger=None, console_log_level=None):
    # make path
    log_dir = os.path.dirname(conf.filename) if conf else './log'
    if not os.path.exists(log_dir):
        os.mkdir(log_dir)
    
    format = '%(asctime)s [%(order_id)s] %(levelname)s [%(module)s:%(lineno)d] %(message)s'
    filename = os.path.join(log_dir, 'log')
    level = logging.INFO

    if conf:
        format = conf.format or format
        filename = conf.filename or filename
        level = int(conf.level) if conf.level else level
        if conf.console_log_level:
            console_log_level = int(conf.console_log_level)
        
    if logger is None:
        logger = logging.getLogger()

    logger.setLevel(level)
    formatter = logging.Formatter(format)

    if filename:
        handler = MultiProcessRotatingFileHandler(filename=filename, when='midnight')
        handler.addFilter(OrderIdFilter())
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    if console_log_level is not None:
        ch = logging.StreamHandler()
        ch.addFilter(OrderIdFilter())
        formatter = logging.Formatter(format)
        ch.setFormatter(logging.Formatter(format))
        ch.setLevel(console_log_level)
        logger.addHandler(ch)


def init_rich(conf, logger=None, console_log_level=None):
    log_dir = os.path.dirname(conf.filename) if conf else "./.logs"
    if not os.path.exists(log_dir):
        os.mkdir(log_dir)
    
    file_format = '%(asctime)s [%(order_id)s] %(levelname)s [%(module)s:%(lineno)d] %(message)s'
    console_format = '[%(order_id)s] %(message)s'
    filename = os.path.join(log_dir, 'log')
    level = logging.INFO

    if conf:
        file_format = conf.format or file_format
        console_format = conf.console_format or console_format
        filename = conf.filename or filename
        level = int(conf.level) if conf.level else level
        if conf.console_log_level:
            console_log_level = int(conf.console_log_level)
        
    if logger is None:
        logger = logging.getLogger()

    logger.setLevel(level)

    if filename:
        file_handler = MultiProcessRotatingFileHandler(filename=filename, when='midnight', backupCount=2)
        file_handler.addFilter(OrderIdFilter())
        file_formatter = logging.Formatter(file_format)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    if console_log_level is not None:
        rich_handler = RichHandler(rich_tracebacks=True)
        rich_handler.addFilter(OrderIdFilter())
        console_formatter = logging.Formatter(console_format)
        rich_handler.setFormatter(console_formatter)
        rich_handler.setLevel(console_log_level)
        logger.addHandler(rich_handler)

def init(conf, logger=None, console_log_level=None):
    
    # make path
    log_dir = os.path.dirname(conf.filename) if conf else "./.logs"
    if not os.path.exists(log_dir):
        os.mkdir(log_dir)

    # format = "%(asctime)s [%(request_id)s] %(levelname)s %(message)s"
    format = "%(asctime)s  %(levelname)s %(message)s"
    filename = os.path.join(log_dir, "log")
    level = logging.INFO

    if conf:
        format = conf.format or format
        filename = conf.filename or filename
        level = int(conf.level) if conf.level else level
        if conf.console_log_level:
            console_log_level = int(conf.console_log_level)

    if logger is None:
        logger = logging.getLogger()

    logger.setLevel(level)
    formatter = logging.Formatter(format)

    if filename:
        handler = MultiProcessRotatingFileHandler(filename=filename, when="midnight")
        handler.addFilter(RequestIdFilter())
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
    if console_log_level is not None:
        ch = logging.StreamHandler()
        ch.addFilter(RequestIdFilter())
        formatter = logging.Formatter(format)
        ch.setFormatter(logging.Formatter(format))
        ch.setLevel(console_log_level)
        logger.addHandler(ch)
