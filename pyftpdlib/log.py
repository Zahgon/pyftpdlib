

import logging
import re
import time

try:
    import curses
except ImportError:
    curses = None

from .utils import term_supports_colors

logger = logging.getLogger("pyftpdlib")


LEVEL = logging.INFO
PREFIX = "[%(levelname)1.1s %(asctime)s]"
PREFIX_MPROC = "[%(levelname)1.1s %(asctime)s %(process)s]"
COLOURED = term_supports_colors()
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class LogFormatter(logging.Formatter):

    PREFIX = PREFIX

    def __init__(self, *args, **kwargs):
        logging.Formatter.__init__(self, *args, **kwargs)
        self._coloured = COLOURED and term_supports_colors()
        if self._coloured:
            curses.setupterm()
            fg_color = (
                curses.tigetstr("setaf") or curses.tigetstr("setf") or ""
            )
            self._colors = {
                logging.DEBUG: str(curses.tparm(fg_color, 4), "ascii"),
                logging.INFO: str(curses.tparm(fg_color, 2), "ascii"),
                logging.WARNING: str(curses.tparm(fg_color, 3), "ascii"),
                logging.ERROR: str(curses.tparm(fg_color, 1), "ascii"),
            }
            self._normal = str(curses.tigetstr("sgr0"), "ascii")



def debug(s, inst=None):
    s = "[debug] " + s
    if inst is not None:
        s += f" ({inst!r})"
    logger.debug(s)


def is_logging_configured():
    if logging.getLogger("pyftpdlib").handlers:
        return True
    return bool(logging.root.handlers)




def config_logging(level=LEVEL, prefix=PREFIX, other_loggers=None):
    key_names = set(
        re.findall(
            r"(?<!%)%\(([^)]+)\)[-# +0-9.hlL]*[diouxXeEfFgGcrs]", prefix
        )
    )
    if "process" not in key_names:
        logging.logProcesses = False
    if "processName" not in key_names:
        logging.logMultiprocessing = False
    if "thread" not in key_names and "threadName" not in key_names:
        logging.logThreads = False
    if (
        "filename" not in key_names
        and "pathname" not in key_names
        and "lineno" not in key_names
        and "module" not in key_names
    ):
        logging._srcfile = None

    handler = logging.StreamHandler()
    formatter = LogFormatter()
    formatter.PREFIX = prefix
    handler.setFormatter(formatter)
    loggers = [logging.getLogger("pyftpdlib")]
    if other_loggers is not None:
        loggers.extend(other_loggers)
    for log in loggers:
        log.setLevel(level)
        log.addHandler(handler)
