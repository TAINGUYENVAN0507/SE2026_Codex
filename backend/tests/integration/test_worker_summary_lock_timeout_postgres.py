"""Worker phải thử lại việc lưu checkpoint khi PostgreSQL giữ khóa quá lâu."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.services.retention import run_retention_cleanup
from app.services.storage.local import LocalStorage
from app.worker.runner import run_worker_once
from tests.integration.test_summary_edit_during_persist_postgres import (
    summary_case,  # noqa: F401
)

pytestmark = pytest.mark.pg_concurrent


@pytest.mark.parametrize("blocked_row", ["summary", "action-item"])
def test_worker_retries_a_bounded_summary_persist_and_reuses_the_checkpoint(
    db_session: Session,
    tmp_path: Path,
    request: pytest.FixtureRequest,
    monkeypatch,
    blocked_row: str,
) -> None:
    _, meeting_id, job_id = request.getfixturevalue("summary_case")
    monkeypatch.setattr(get_settings(), "DB_LOCK_TIMEOUT_MS", 150)
    job = db_session.get(Job, job_id)
    job.status, job.from_stage = "queued", "summarize"
    meeting = db_session.get(Meeting, meeting_id)
    meeting.audio_path = None
    meeting.retention_until = datetime.now(UTC) - timedelta(days=1)
    item = ActionItem(
        meeting_id=meeting_id, description="Công việc AI cũ", source="ai", status="open", version=1
    )
    db_session.add(item)
    db_session.commit()
    item_id = item.id
    storage = LocalStorage(tmp_path / "storage")
    summary = select(Summary).where(Summary.meeting_id == meeting_id)
    original = db_session.scalars(summary).one().content
    output = select(AIOutput).where(AIOutput.job_id == job_id, AIOutput.stage == "summarize")
    model = Summary if blocked_row == "summary" else ActionItem

    with Session(db_session.get_bind()) as blocker:
        blocker.scalars(select(model).where(model.meeting_id == meeting_id).with_for_update()).one()
        started = perf_counter()
        assert run_worker_once(db_session, storage, backend="fake")
        elapsed = perf_counter() - started
        db_session.expire_all()
        job = db_session.get(Job, job_id)
        assert job.status == "retry_scheduled" and job.error_code == "SUMMARY_LOCK_TIMEOUT"
        assert job.attempt == 2 and job.next_run_at is not None and job.locked_by is None
        assert elapsed < 5, elapsed
        assert db_session.scalars(summary).one().content == original
        assert db_session.get(ActionItem, item_id).description == "Công việc AI cũ"
        assert db_session.scalars(output).first() is None

    checkpoint = next(storage.base_dir.rglob("summary.json"))
    before_retry = checkpoint.stat().st_mtime_ns, checkpoint.read_bytes()
    assert run_retention_cleanup(db_session, storage).audio_expired_meetings == 0
    assert (checkpoint.stat().st_mtime_ns, checkpoint.read_bytes()) == before_retry
    assert run_worker_once(db_session, storage, backend="fake", now=job.next_run_at)
    db_session.expire_all()
    recovered = db_session.get(Job, job_id)
    assert recovered.status == "succeeded"
    assert recovered.error_code is None and recovered.error_message is None
    assert recovered.next_run_at is None
    assert db_session.scalars(output).one().payload == json.loads(before_retry[1])
    assert (checkpoint.stat().st_mtime_ns, checkpoint.read_bytes()) == before_retry
    assert run_retention_cleanup(db_session, storage).audio_expired_meetings == 1
    assert not checkpoint.exists()
    assert db_session.scalars(output).one().payload == json.loads(before_retry[1])
