import logging
import re
from datetime import datetime
from pathlib import Path

from app.core.config import settings

FORMAT = "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s"
_SAFE_NAME = re.compile(r"[A-Za-z0-9_-]+")


def level_name(levelno: int) -> str:
    """CRITICAL goes with ERROR: one file to read when something broke."""
    if levelno >= logging.ERROR:
        return "error"
    if levelno >= logging.WARNING:
        return "warning"
    if levelno >= logging.INFO:
        return "info"
    return "debug"


class DailyFolderHandler(logging.Handler):
    """Writes each record to <log_dir>/<YYYY-MM-DD>/, one file per level: info.log, warning.log, error.log.

    A record with extra={"log_file": "payment"} goes to payment-info.log, payment-error.log... instead.
    Tracebacks are written whole, library frames included: the cause is often in them.
    """

    def __init__(self, log_dir: str | Path, level: int = logging.NOTSET):
        super().__init__(level)
        self.log_dir = Path(log_dir)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            day = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d")
            name = getattr(record, "log_file", None)
            # The name becomes part of a path: "../x" would write outside the log folder.
            if not isinstance(name, str) or not _SAFE_NAME.fullmatch(name):
                name = None
            level = level_name(record.levelno)
            path = self.log_dir / day / (f"{name}-{level}.log" if name else f"{level}.log")
            path.parent.mkdir(parents=True, exist_ok=True)
            # ponytail: opens the file per record; fine at error volume, keep one handle per file if debug logs get heavy
            with path.open("a", encoding="utf-8") as f:
                f.write(self.format(record) + "\n")
        except Exception:
            self.handleError(record)


def one_line(value: object) -> str:
    """Strip CR/LF from a value the client controls: a newline in it would forge a whole log line."""
    return str(value).replace("\r", "").replace("\n", "")


def setup_logging() -> None:
    """Send every logger under "app" (logging.getLogger(__name__) in app/*) to the daily folders."""
    logger = logging.getLogger("app")
    logger.setLevel(settings.log_level)
    if not any(isinstance(h, DailyFolderHandler) for h in logger.handlers):
        handler = DailyFolderHandler(settings.log_dir)
        handler.setFormatter(logging.Formatter(FORMAT))
        logger.addHandler(handler)
