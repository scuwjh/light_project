"""
Logging utilities with configurable levels and handlers.

Supports:
- File logging with UTF-8 encoding
- Console logging
- Configurable log levels via environment variable
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .config import LOG_DIR, get_config


# Default log format
DEFAULT_FORMAT = "%(asctime)s - %(levelname)s - %(message)s"


def setup_logging(
    log_level: Optional[str] = None,
    log_file: Optional[Path] = None,
    format_str: Optional[str] = None,
) -> logging.Logger:
    """
    Setup logging configuration.

    Args:
        log_level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
                   Can be overridden by LOG_LEVEL env var
        log_file: Optional custom log file path
        format_str: Optional custom format string

    Returns:
        Configured logger instance
    """
    config = get_config()

    # Determine log level
    if log_level is None:
        log_level = os.getenv("LOG_LEVEL", "INFO")
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # Determine log file
    if log_file is None:
        log_file = LOG_DIR / f"eval_{datetime.now(timezone.utc).strftime('%Y%m%d')}.log"

    # Format
    if format_str is None:
        format_str = DEFAULT_FORMAT

    # Configure handlers
    handlers = [
        logging.StreamHandler(sys.stdout),
    ]

    # Add file handler
    handlers.append(
        logging.FileHandler(log_file, encoding="utf-8", errors="ignore")
    )

    # Configure root logger
    logging.basicConfig(
        level=numeric_level,
        format=format_str,
        handlers=handlers,
    )

    # Get logger for this module
    logger = logging.getLogger(__name__)

    logger.debug(f"Logging initialized: level={log_level}, file={log_file}")

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger with the given name.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Logger instance
    """
    return logging.getLogger(name)


def configure_stdio() -> None:
    """Configure stdin/stdout/stderr for UTF-8 encoding."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="ignore")
            except Exception:
                continue


# Import os for env var access
import os
