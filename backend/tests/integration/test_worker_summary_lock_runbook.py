"""Thực hành tìm session chặn worker và xác nhận job tự thử lại."""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.models.job import Job
from app.db.models.summary import Summary
from app.db.session import get_db
from app.main import create_app
from app.services.storage.local import LocalStorage
from app.worker.runner import run_worker_once
from tests.integration.test_summary_edit_during_persist_postgres import (
    summary_case,  # noqa: F401
)

pytestmark = pytest.mark.pg_concurrent

BLOCKING_SESSIONS = text("""
    SELECT waiting.pid, waiting.wait_event, blocking.state, blocking.pid AS blocker_pid
    FROM pg_stat_activity AS waiting
    CROSS JOIN LATERAL unnest(pg_blocking_pids(waiting.pid)) AS holder(pid)
    JOIN pg_stat_activity AS blocking ON blocking.pid = holder.pid
    WHERE waiting.datname = current_database() AND waiting.wait_event_type = 'Lock'
      AND blocking.pid = :pid
""")
LOCKS = text("""
    SELECT pid, locktype, mode, granted
    FROM pg_locks
    WHERE pid IN (:waiting, :blocking)
""")


def test_runbook_identifies_the_summary_blocker_and_confirms_retry(
    db_session: Session,
    tmp_path: Path,
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user, meeting_id, job_id = request.getfixturevalue("summary_case")
    monkeypatch.setattr(get_settings(), "DB_LOCK_TIMEOUT_MS", 1000)
    caplog.set_level(logging.INFO, logger="backend.worker")
    engine = db_session.get_bind()
    job = db_session.get(Job, job_id)
    job.status, job.from_stage = "queued", "summarize"
    db_session.commit()
    storage = LocalStorage(tmp_path / "storage")
    timings = {}

    def measure(name, operation):
        started = perf_counter()
        result = operation()
        timings[name] = round((perf_counter() - started) * 1000, 3)
        return result

    def sessions():
        with Session(engine) as session:
            yield session

    def run_worker(now=None):
        with Session(engine) as session:
            assert run_worker_once(session, storage, backend="fake", now=now)

    app = create_app()
    app.dependency_overrides[get_db] = sessions
    app.dependency_overrides[get_current_user] = lambda: user
    url = f"/api/v1/jobs/{job_id}"

    with (
        TestClient(app) as client,
        ThreadPoolExecutor(1) as pool,
        Session(engine) as blocker,
        engine.connect().execution_options(isolation_level="AUTOCOMMIT") as monitor,
    ):
        blocker.scalar(select(Summary).where(Summary.meeting_id == meeting_id).with_for_update())
        pid = blocker.scalar(text("SELECT pg_backend_pid()"))
        worker = pool.submit(run_worker)

        def find_waiter():
            deadline = perf_counter() + 5
            while not worker.done() and perf_counter() < deadline:
                row = monitor.execute(BLOCKING_SESSIONS, {"pid": pid}).first()
                if row is not None:
                    return row
                sleep(0.01)
            raise AssertionError("Không tìm được worker đang chờ khóa.")

        waiting = measure("find_blocker_ms", find_waiter)
        assert waiting.blocker_pid == pid and waiting.state == "idle in transaction"
        locks = measure(
            "read_pg_locks_ms",
            lambda: monitor.execute(LOCKS, {"waiting": waiting.pid, "blocking": pid}).all(),
        )
        assert any(lock.pid == waiting.pid and not lock.granted for lock in locks)
        assert any(lock.pid == pid and lock.granted for lock in locks)
        running = measure("get_running_ms", lambda: client.get(url))
        assert running.json()["status"] == "running"
        measure("wait_for_retry_ms", lambda: worker.result(timeout=8))

        retry = measure("get_retry_ms", lambda: client.get(url)).json()
        assert retry["status"] == "retry_scheduled"
        assert retry["error"]["code"] == "SUMMARY_LOCK_TIMEOUT"
        events = measure(
            "filter_worker_log_ms",
            lambda: [
                record
                for record in caplog.records
                if getattr(record, "job_id", None) == job_id
                and getattr(record, "event", None) == "job_retry_scheduled"
            ],
        )
        assert len(events) == 1
        assert events[0].stage == "summarize" and events[0].error_code == "SUMMARY_LOCK_TIMEOUT"

        measure("release_lock_ms", blocker.rollback)
        db_session.expire_all()
        next_run_at = db_session.get(Job, job_id).next_run_at
        measure("rerun_worker_ms", lambda: run_worker(next_run_at))
        finished = measure("get_succeeded_ms", lambda: client.get(url)).json()
        assert finished["status"] == "succeeded" and finished["error"] is None

    print(json.dumps(timings, sort_keys=True))
