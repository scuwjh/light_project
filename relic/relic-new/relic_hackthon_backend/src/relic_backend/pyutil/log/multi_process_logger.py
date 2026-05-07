from __future__ import annotations

import os
import time
from logging import LogRecord
from logging.handlers import BaseRotatingHandler, TimedRotatingFileHandler


class MultiProcessRotatingFileHandler(TimedRotatingFileHandler):
    """Timed rotating handler with basic multi-process safety."""

    def __init__(
        self,
        filename: str,
        when: str = "h",
        interval: int = 1,
        backupCount: int = 0,
        encoding: str | None = None,
        delay: bool = False,
        utc: bool = False,
    ) -> None:
        super().__init__(filename, when, interval, backupCount, encoding, delay, utc)
        self.last_rollover_at = 0
        if not os.path.exists(self.baseFilename):
            self.dev = -1
            self.ino = -1
        else:
            stat = os.stat(self.baseFilename)
            self.dev = stat.st_dev
            self.ino = stat.st_ino

    def emit(self, record: LogRecord) -> None:
        current_time = int(time.time())
        if self.last_rollover_at < current_time < self.last_rollover_at + 600:
            if not os.path.exists(self.baseFilename):
                stat = None
                changed = True
            else:
                stat = os.stat(self.baseFilename)
                changed = (stat.st_dev != self.dev) or (stat.st_ino != self.ino)

            if changed and self.stream is not None:
                self.stream.flush()
                self.stream.close()
                self.stream = self._open()
                if stat is None:
                    stat = os.stat(self.baseFilename)
                self.dev = stat.st_dev
                self.ino = stat.st_ino

        BaseRotatingHandler.emit(self, record)

    def doRollover(self) -> None:  # noqa: N802
        if self.stream is not None:
            self.stream.close()
            self.stream = None

        current_period_start = self.rolloverAt - self.interval
        if self.utc:
            time_tuple = time.gmtime(current_period_start)
        else:
            time_tuple = time.localtime(current_period_start)

        destination_filename = f"{self.baseFilename}.{time.strftime(self.suffix, time_tuple)}"
        if os.path.exists(destination_filename):
            stat = os.stat(destination_filename)
            last_modified = int(stat.st_mtime)
            current_time = int(time.time())
            if last_modified + 3600 < current_time:
                os.remove(destination_filename)
                os.rename(self.baseFilename, destination_filename)
        else:
            try:
                os.rename(self.baseFilename, destination_filename)
            except OSError:
                pass

        if self.backupCount > 0:
            for old_file in self.getFilesToDelete():
                os.remove(old_file)

        self.stream = self._open()
        current_time = int(time.time())
        next_rollover = self.computeRollover(current_time)
        while next_rollover <= current_time:
            next_rollover += self.interval

        if (self.when == "MIDNIGHT" or self.when.startswith("W")) and not self.utc:
            dst_now = time.localtime(current_time)[-1]
            dst_rollover = time.localtime(next_rollover)[-1]
            if dst_now != dst_rollover:
                if not dst_now:
                    next_rollover -= 3600
                else:
                    next_rollover += 3600

        self.last_rollover_at = self.rolloverAt
        self.rolloverAt = next_rollover

