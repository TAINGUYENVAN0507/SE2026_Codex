"""Kiểm tra ngoại lệ bất ngờ không đưa nội dung vào log worker (BE-19)."""

import json
import logging
from contextlib import nullcontext

import pytest

from app.core.logging import JSONLogFormatter
from app.services.retention import CleanupResult
from app.worker import runner


@pytest.mark.parametrize(
    ("fault", "event"),
    [
        ("reap_expired_jobs", "worker_reaper_error"),
        ("run_retention_cleanup", "worker_cleanup_error"),
        ("run_worker_once", "worker_loop_error"),
    ],
)
def test_worker_loop_records_error_type_without_details(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, fault: str, event: str
) -> None:
    canary = "CANARY_WORKER_EXCEPTION_9a73"

    def fail(*args, **kwargs) -> None:
        raise RuntimeError(canary)

    def stop(*args) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("signal.signal", lambda *args: None)
    monkeypatch.setattr("app.db.session.get_session_factory", lambda: nullcontext)
    monkeypatch.setattr("app.services.storage.get_storage", lambda: None)
    monkeypatch.setattr(runner, "setup_logging", lambda: None)
    monkeypatch.setattr(runner, "reap_expired_jobs", lambda db: [])
    monkeypatch.setattr(
        runner, "run_retention_cleanup", lambda *a, **kw: CleanupResult(0, 0, False)
    )
    monkeypatch.setattr(runner, "run_worker_once", lambda *a, **kw: False)
    monkeypatch.setattr(runner, fault, fail)
    monkeypatch.setattr(runner.time, "sleep", stop)

    with pytest.raises(KeyboardInterrupt):
        runner.run_worker_loop(
            worker_id="test-worker", reaper_interval_sec=0, cleanup_interval_sec=0
        )

    (error,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    formatted = JSONLogFormatter().format(error)
    assert canary not in formatted
    entry = json.loads(formatted)
    assert (entry["event"], entry["worker_id"], entry["exception_type"]) == (
        event,
        "test-worker",
        "RuntimeError",
    )
