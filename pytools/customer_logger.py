import logging
import datetime
from pytz import timezone
import os
import sys


def setup_logger(save_dir, name=None, log_level=logging.DEBUG):
    if not name:
        logger = logging.getLogger()
        name = "api_svr"
    else:
        logger = logging.getLogger(name=name)
    logger.setLevel(log_level)

    ch = logging.StreamHandler(stream=sys.stdout)
    ch.setLevel(log_level)
    formatter = logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s")
    formatter.converter = lambda *args: datetime.datetime.now(
        tz=timezone("UTC")
    ).timetuple()
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    if save_dir:
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
        fh = logging.FileHandler(os.path.join(save_dir, "api_log.txt"), mode="a+")
        fh.setLevel(log_level)
        fh.setFormatter(formatter)
        logger.addHandler(fh)

    return logger
