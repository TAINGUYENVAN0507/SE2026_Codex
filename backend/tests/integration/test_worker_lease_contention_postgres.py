"""Kiểm tra thứ tự heartbeat và bàn giao lease dưới khóa hàng PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from queue import Queue
from time import monotonic, sleep

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.job import Job
from app.worker.queue import JobClaim, claim_job
from app.worker.reaper import LeaseLostError, heartbeat_job, reap_expired_jobs
from tests.integration.test_worker_lease_postgres import (
    BASE_TIME,
    leased_job,  # noqa: F401
)

pytestmark = pytest.mark.pg_concurrent


@pytest.mark.parametrize("replacement_first", [False, True], ids=["heartbeat-first", "claim-first"])
def test_heartbeat_cannot_overwrite_lease_during_handoff(
    db_session: Session, request: pytest.FixtureRequest, replacement_first: bool
) -> None:
    original: Job = request.getfixturevalue("leased_job")
    job_id = original.id
    claim = JobClaim(job_id, original.locked_by, original.claim_id)
    engine = db_session.get_bind()
    at = BASE_TIME + timedelta(seconds=11)
    contender_pid: Queue[int] = Queue()

    def late_heartbeat() -> None:
        with Session(engine) as old_worker:
            stale = old_worker.get(Job, job_id)
            contender_pid.put(old_worker.scalar(text("SELECT pg_backend_pid()")))
            with pytest.raises(LeaseLostError):
                heartbeat_job(old_worker, stale, now=at, claim=claim)

    if replacement_first:
        assert len(reap_expired_jobs(db_session, now=at)) == 1
        assert claim_job(db_session, "worker-test", now=at) is not None

    db_session.execute(select(Job.id).where(Job.id == job_id).with_for_update()).one()
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(late_heartbeat)
        try:
            if replacement_first:
                future.result(timeout=2)
            else:
                pid = contender_pid.get(timeout=2)
                deadline = monotonic() + 2
                while not db_session.scalar(
                    text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"), {"pid": pid}
                ):
                    assert monotonic() < deadline, "Heartbeat chưa chờ khóa hàng job"
                    sleep(0.01)
                assert len(reap_expired_jobs(db_session, now=at)) == 1
        finally:
            db_session.rollback()
        future.result(timeout=4)

    if not replacement_first:
        assert claim_job(db_session, "worker-test", now=at) is not None
    replacement = db_session.get(Job, job_id)
    assert replacement.status == "running" and replacement.attempt == 2
    assert replacement.claim_id and replacement.claim_id != claim.claim_id
    assert replacement.locked_until == at + timedelta(seconds=60)
