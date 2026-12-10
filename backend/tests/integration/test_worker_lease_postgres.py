"""Kiểm tra tranh chấp quyền giữ lease trên PostgreSQL (BE-08)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.worker.queue import claim_job, enqueue_job
from app.worker.reaper import heartbeat_job, reap_expired_jobs

pytestmark = pytest.mark.pg_concurrent
BASE_TIME = datetime(2026, 12, 10, tzinfo=UTC)


@pytest.fixture
def leased_job(db_session: Session) -> Job:
    user = User(email="lease-test@example.com", display_name="Kiểm thử lease", password_hash="x")
    db_session.add(user)
    db_session.flush()
    meeting = Meeting(owner_id=user.id, title="Kiểm thử lease", source="upload", status="queued")
    db_session.add(meeting)
    db_session.flush()
    enqueue_job(db_session, meeting.id, now=BASE_TIME)
    db_session.commit()
    job = claim_job(db_session, "worker-test", now=BASE_TIME, lease_duration_sec=10)
    assert job is not None
    return job


@pytest.mark.parametrize("renew", [False, True])
def test_reaper_skips_a_locked_job_then_observes_committed_lease(
    db_session: Session, leased_job: Job, renew: bool
) -> None:
    job_id = leased_job.id
    reap_time = BASE_TIME + timedelta(seconds=11)
    with Session(db_session.get_bind()) as other:
        db_session.execute(select(Job.id).where(Job.id == job_id).with_for_update()).one()
        assert reap_expired_jobs(other, now=reap_time) == []
        if renew:
            heartbeat_job(db_session, leased_job, now=BASE_TIME + timedelta(seconds=9))
            assert reap_expired_jobs(other, now=reap_time) == []
        else:
            assert [job.id for job in reap_expired_jobs(db_session, now=reap_time)] == [job_id]
            assert reap_expired_jobs(other, now=reap_time) == []

        observed = other.get(Job, job_id)
        assert observed is not None
        assert (observed.status, observed.attempt) == (("running", 1) if renew else ("queued", 2))
