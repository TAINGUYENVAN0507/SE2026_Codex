"""Kiểm tra checkpoint khi process worker chết sau merge (BE-07, BE-15)."""

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.transcript import Segment
from app.services.storage import LocalStorage
from app.worker.reaper import reap_expired_jobs, release_job_on_sigterm
from tests.integration.test_worker_lease_postgres import (
    BASE_TIME,
    job_storage,  # noqa: F401
    leased_job,  # noqa: F401
)

pytestmark = pytest.mark.pg_concurrent

WORKER_COMMAND = """
import os
import sys
from datetime import datetime
from pathlib import Path

from app.db.session import get_session_factory
from app.services.storage import LocalStorage
from app.worker.runner import run_worker_once

def stop_after_merge(stage, artifact_path):
    if sys.argv[3] == "stop" and stage.value == "merge":
        os._exit(86)

with get_session_factory()() as db:
    assert run_worker_once(
        db, LocalStorage(Path(sys.argv[1])), worker_id="replacement-test", backend="fake",
        now=datetime.fromisoformat(sys.argv[2]), on_stage_done_callback=stop_after_merge,
        env={"FAKE_SCENARIO": "ok"},
    )
"""


def test_new_process_resumes_checkpoint_without_duplicate_persistence(
    db_session: Session, request: pytest.FixtureRequest
) -> None:
    active_job: Job = request.getfixturevalue("leased_job")
    storage: LocalStorage = request.getfixturevalue("job_storage")
    job_id, meeting_id = active_job.id, active_job.meeting_id
    release_job_on_sigterm(db_session, active_job, now=BASE_TIME)
    db_url = db_session.get_bind().url.render_as_string(hide_password=False)
    env = {**os.environ, "DATABASE_URL": db_url, "PYTHONIOENCODING": "utf-8"}

    def run_process(mode: str, seconds: int, expected_code: int) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                WORKER_COMMAND,
                str(storage.base_dir),
                (BASE_TIME + timedelta(seconds=seconds)).isoformat(),
                mode,
            ],
            cwd=Path(__file__).resolve().parents[2],
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=45,
            check=False,
        )
        assert result.returncode == expected_code, result.stderr

    run_process("stop", 1, 86)
    db_session.expire_all()
    interrupted = db_session.get(Job, job_id)
    assert interrupted.status == "running" and interrupted.attempt == 1
    checkpoint = storage.base_dir / "artifacts" / meeting_id / job_id / "transcript.json"
    original_checkpoint = checkpoint.stat().st_mtime_ns, checkpoint.read_bytes()
    outputs = select(AIOutput).where(AIOutput.job_id == job_id).order_by(AIOutput.stage)
    segments = select(Segment.id).where(Segment.meeting_id == meeting_id).order_by(Segment.idx)
    original_output = db_session.scalars(outputs).one().id
    original_segments = db_session.scalars(segments).all()
    assert original_segments

    assert [
        job.id for job in reap_expired_jobs(db_session, now=BASE_TIME + timedelta(seconds=62))
    ] == [job_id]
    run_process("resume", 63, 0)
    db_session.expire_all()
    final = db_session.get(Job, job_id)
    assert (final.status, final.attempt) == ("succeeded", 2)
    assert (checkpoint.stat().st_mtime_ns, checkpoint.read_bytes()) == original_checkpoint
    merge, summary = db_session.scalars(outputs).all()
    assert (merge.stage, merge.id, summary.stage) == ("merge", original_output, "summarize")
    assert db_session.scalars(segments).all() == original_segments
