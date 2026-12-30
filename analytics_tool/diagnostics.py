"""Local, bounded diagnostics. Never record arbitrary stdout, API payloads or exception text."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import traceback

from .config import BASE

LOG = logging.getLogger("metrivue.diagnostics")
LOG.propagate = False
LOG.addHandler(logging.NullHandler())
LOG_DIR = "diagnostics"
LOG_NAME = "metrivue.log"


def start_log(base=BASE):
    """Return the local log path or None when the directory cannot be written."""
    path = Path(base) / LOG_DIR / LOG_NAME
    for handler in LOG.handlers[:]:
        if isinstance(handler, RotatingFileHandler):
            LOG.removeHandler(handler)
            handler.close()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=256 * 1024, backupCount=2, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.setLevel(logging.INFO)
    LOG.addHandler(handler)
    return path


def event(code):
    """Only call with fixed developer-authored codes, never with user/API values."""
    LOG.info("%s", code)


def failure(code, exc, tb=None):
    """Keep type and code locations, not the exception value, source text or locals."""
    frames = traceback.extract_tb(tb if tb is not None else exc.__traceback__)
    locations = " > ".join(f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in frames[-12:])
    status = getattr(getattr(exc, "resp", None), "status", None)
    suffix = f" HTTP={status}" if isinstance(status, int) and 100 <= status <= 599 else ""
    LOG.error("%s %s%s %s", code, type(exc).__name__, suffix, locations)
