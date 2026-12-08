"""Đo các bước tìm transaction giữ khóa theo runbook RE-018 trên dữ liệu tổng hợp."""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.models.meeting import Meeting
from app.db.session import get_db
from app.main import create_app
from app.services.meetings.locking import LOCK_TIMEOUTS
from app.services.storage import get_storage
from app.services.storage.local import LocalStorage
from tests.integration.test_rerun_in_progress_postgres import (
    _meeting_with_transcript,
    _wait_for_meeting_lock,
)

pytestmark = pytest.mark.pg_concurrent


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    """Thư mục dữ liệu riêng, không ghi vào appdata đang dùng."""
    return LocalStorage(base_dir=tmp_path)


BLOCKING_TRANSACTIONS_SQL = """
SELECT blocked.pid AS blocked_pid, holder.pid AS blocking_pid,
       blocked.wait_event_type, holder.state AS blocking_state,
       clock_timestamp() - holder.xact_start AS holding_duration,
       waiting.locktype
FROM pg_stat_activity AS blocked
JOIN pg_locks AS waiting ON waiting.pid = blocked.pid AND NOT waiting.granted
JOIN pg_stat_activity AS holder ON holder.pid = ANY(pg_blocking_pids(blocked.pid))
WHERE blocked.datname = current_database() AND blocked.wait_event_type = 'Lock'
"""


def test_runbook_finds_the_blocker_and_confirms_timeout_recovery(
    db_session: Session, storage, monkeypatch, caplog
) -> None:
    """Tìm khóa khi request đang chờ, đọc event/metric rồi xác nhận sửa lại thành công."""
    monkeypatch.setenv("DB_LOCK_TIMEOUT_MS", "700")
    get_settings.cache_clear()
    caplog.set_level(logging.WARNING)
    timings = {}
    user, meeting, _, segment = _meeting_with_transcript(db_session, storage, "ready", "succeeded")
    meeting_id, segment_id = meeting.id, segment.id
    engine = db_session.get_bind()
    app = create_app()

    def independent_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = independent_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_storage] = lambda: storage
    url = f"/api/v1/meetings/{meeting_id}/segments/{segment_id}"
    counter_before = LOCK_TIMEOUTS._value.get()
    try:
        with Session(engine) as blocker, TestClient(app) as client, ThreadPoolExecutor() as pool:
            started = perf_counter()
            blocker.execute(select(Meeting).where(Meeting.id == meeting_id).with_for_update())
            timings["hold_lock_ms"] = (perf_counter() - started) * 1000
            started = perf_counter()
            pending = pool.submit(
                client.patch, url, json={"text": "Bản sửa tổng hợp", "version": 1}
            )
            _wait_for_meeting_lock(db_session, pending)
            query_started = perf_counter()
            with engine.connect() as monitor:
                rows = monitor.execute(text(BLOCKING_TRANSACTIONS_SQL)).mappings().all()
            timings["diagnose_sql_ms"] = (perf_counter() - query_started) * 1000
            assert rows and all(row["wait_event_type"] == "Lock" for row in rows)
            assert any(row["blocking_state"] == "idle in transaction" for row in rows)
            response = pending.result(timeout=2)
            timings["request_timeout_ms"] = (perf_counter() - started) * 1000
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
            assert response.headers["Retry-After"] == "2"
            assert timings["request_timeout_ms"] < 1700
            assert LOCK_TIMEOUTS._value.get() == counter_before + 1
            assert any(
                getattr(record, "event", None) == "meeting_lock_timeout"
                for record in caplog.records
            )
            query_started = perf_counter()
            blocker.rollback()
            retried = client.patch(url, json={"text": "Bản sửa tổng hợp", "version": 1})
            timings["release_and_retry_ms"] = (perf_counter() - query_started) * 1000
            assert retried.status_code == 200 and retried.json()["version"] == 2
            query_started = perf_counter()
            metrics = client.get("/metrics")
            timings["read_metrics_ms"] = (perf_counter() - query_started) * 1000
            assert metrics.status_code == 200
            assert "meeting_lock_timeouts_total" in metrics.text
        print(
            "LOCK_RUNBOOK_MEASUREMENT="
            + json.dumps(
                {
                    "timings_ms": {key: round(value, 3) for key, value in timings.items()},
                    "blocked_rows": len(rows),
                    "timeout_status": response.status_code,
                    "retry_status": retried.status_code,
                    "counter_delta": 1,
                }
            )
        )
    finally:
        get_settings.cache_clear()
