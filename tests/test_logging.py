import logging
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import register_exception_handlers
from app.core.logging import FORMAT, DailyFolderHandler


@pytest.fixture
def log_dir(tmp_path):
    handler = DailyFolderHandler(tmp_path)
    handler.setFormatter(logging.Formatter(FORMAT))
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield tmp_path / datetime.now().strftime("%Y-%m-%d")
    logger.removeHandler(handler)


app = FastAPI()
register_exception_handlers(app)


@app.get("/boom")
def boom():
    raise RuntimeError("database exploded")


client = TestClient(app, raise_server_exceptions=False)


def test_unexpected_error_is_logged_and_hidden(log_dir):
    r = client.get("/boom?token=secret", headers={"User-Agent": "evil\r\n[2026-01-01 00:00:00] [ERROR] forged"})

    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error"}  # no trace leaks to the client

    log = (log_dir / "error.log").read_text(encoding="utf-8")
    assert "GET /boom" in log and "RuntimeError: database exploded" in log  # request line + traceback
    assert "secret" not in log  # query string not logged
    assert "\n[2026-01-01" not in log  # CR/LF stripped: the forged line stayed inside the real one


def test_one_file_per_level(log_dir):
    logger = logging.getLogger("app.demo")
    logger.info("started")
    logger.warning("slow")
    logger.error("failed")
    logger.critical("down")

    read = lambda name: (log_dir / name).read_text(encoding="utf-8")  # noqa: E731
    assert "started" in read("info.log") and "slow" not in read("info.log")
    assert "slow" in read("warning.log") and "failed" not in read("warning.log")
    assert "failed" in read("error.log") and "down" in read("error.log")  # CRITICAL joins ERROR
    assert "started" not in read("error.log")


def test_log_file_name_from_extra(log_dir):
    logger = logging.getLogger("app.payment")
    logger.info("charge started", extra={"log_file": "payment"})
    logger.error("charge failed", extra={"log_file": "payment"})
    logger.error("escape attempt", extra={"log_file": "../../outside"})

    assert "charge started" in (log_dir / "payment-info.log").read_text(encoding="utf-8")
    assert "charge failed" in (log_dir / "payment-error.log").read_text(encoding="utf-8")
    assert "escape attempt" in (log_dir / "error.log").read_text(encoding="utf-8")  # unsafe name falls back
