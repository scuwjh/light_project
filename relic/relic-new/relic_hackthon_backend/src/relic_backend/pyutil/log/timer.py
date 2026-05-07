from __future__ import annotations

import logging
import time
from types import TracebackType


class Timer:
    def __init__(self, name: str | None = None, logger: logging.Logger | None = None) -> None:
        self.name = name or ""
        self.logger = logger if logger is not None else logging.getLogger()
        self.start_time = 0.0

    def __enter__(self) -> "Timer":
        self.start_time = time.time()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        now = time.time()
        self.logger.info("%s cost:%s", self.name, now - self.start_time)

