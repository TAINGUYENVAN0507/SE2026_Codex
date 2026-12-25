"""Kiểm tra tranh chấp quyền giữ lease trên PostgreSQL (BE-08)."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from meeting_pipeline.errors import ErrorCode, PermanentPipelineError
from meeting_pipeline.runner import PipelineOutcome, Stage
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.v1.jobs import serialize_job
from app.core.logging import JSONLogFormatter
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.services.storage import LocalStorage
from app.worker import runner
from app.worker.queue import (
    JobClaim,
    claim_job,
    complete_job,
    enqueue_job,
    fail_job,
    schedule_retry,
)
from app.worker.reaper import (
    LeaseLostError,
    heartbeat_job,
    reap_expired_jobs,
    release_job_on_sigterm,
)

pytestmark = pytest.mark.pg_concurrent
BASE_TIME = datetime(2026, 12, 10, tzinfo=UTC)
FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "pipeline"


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


def test_restart_with_same_worker_name_does_not_inherit_old_heartbeat(
    db_session: Session, leased_job: Job
) -> None:
    job_id = leased_job.id
    old_claim = JobClaim(job_id, leased_job.locked_by, leased_job.claim_id)
    assert old_claim.claim_id is not None

    release_job_on_sigterm(db_session, leased_job, now=BASE_TIME + timedelta(seconds=1))
    with Session(db_session.get_bind()) as other:
        replacement = claim_job(other, "worker-test", now=BASE_TIME + timedelta(seconds=2))
        assert replacement is not None
        assert replacement.claim_id and replacement.claim_id != old_claim.claim_id
        assert replacement.attempt == 1
        expected_deadline = replacement.locked_until

        with pytest.raises(LeaseLostError):
            heartbeat_job(
                db_session, leased_job, now=BASE_TIME + timedelta(seconds=3), claim=old_claim
            )

        other.refresh(replacement)
        assert replacement.locked_until == expected_deadline


@pytest.mark.parametrize("transition", ["success", "failure", "retry"])
def test_replacement_rejects_old_terminal_or_retry_update(
    db_session: Session, leased_job: Job, transition: str
) -> None:
    old_claim = JobClaim(leased_job.id, leased_job.locked_by, leased_job.claim_id)
    at = BASE_TIME + timedelta(seconds=11)
    with Session(db_session.get_bind()) as other:
        assert len(reap_expired_jobs(other, now=at)) == 1
        replacement = claim_job(other, "worker-test", now=at)
        assert replacement is not None
        with pytest.raises(LeaseLostError):
            if transition == "success":
                complete_job(db_session, leased_job, now=at, claim=old_claim)
            elif transition == "failure":
                fail_job(
                    db_session, leased_job, "TEST_FAILURE", "Lỗi tổng hợp", now=at, claim=old_claim
                )
            else:
                schedule_retry(
                    db_session, leased_job, at + timedelta(seconds=30), now=at, claim=old_claim
                )

        other.refresh(replacement)
        assert (replacement.status, replacement.attempt, replacement.progress) == ("running", 2, 0)
        assert replacement.error_code is None and replacement.next_run_at is None


def test_replacement_rejects_late_sigterm_from_previous_claim(
    db_session: Session, leased_job: Job
) -> None:
    old_claim = JobClaim(leased_job.id, leased_job.locked_by, leased_job.claim_id)
    at = BASE_TIME + timedelta(seconds=11)
    with Session(db_session.get_bind()) as other:
        assert len(reap_expired_jobs(other, now=at)) == 1
        replacement = claim_job(other, "worker-test", now=at)
        assert replacement is not None
        with pytest.raises(LeaseLostError):
            release_job_on_sigterm(db_session, leased_job, now=at, claim=old_claim)
        other.refresh(replacement)
        assert (replacement.status, replacement.attempt) == ("running", 2)

        release_job_on_sigterm(other, replacement, now=at)
        assert (replacement.status, replacement.attempt) == ("queued", 2)
        assert replacement.claim_id is None


@pytest.fixture
def job_storage(db_session: Session, leased_job: Job, tmp_path: Path) -> LocalStorage:
    storage = LocalStorage(base_dir=tmp_path)
    meeting = db_session.get(Meeting, leased_job.meeting_id)
    saved = storage.save_upload(meeting.id, "wav", b"RIFF____WAVE")
    meeting.audio_path = saved.path
    db_session.commit()
    return storage


def test_merge_after_losing_claim_cannot_persist_transcript(
    db_session: Session,
    leased_job: Job,
    job_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    at = BASE_TIME + timedelta(seconds=11)
    artifact = FIXTURES / "transcript.json"

    def emit_merge(spec, *, on_stage_done, **kwargs):
        on_stage_done(Stage.MERGE, artifact)
        return PipelineOutcome({Stage.MERGE: "succeeded"}, artifact, None, [], {})

    def handoff_before_merge(spec, **kwargs):
        with Session(db_session.get_bind()) as replacement_db:
            assert len(reap_expired_jobs(replacement_db, now=at)) == 1
            assert claim_job(replacement_db, "worker-test", now=at) is not None
        return emit_merge(spec, **kwargs)

    monkeypatch.setattr(runner, "run_job", handoff_before_merge)
    runner.process_job(db_session, leased_job, job_storage, now=BASE_TIME)
    with Session(db_session.get_bind()) as replacement_db:
        replacement = replacement_db.get(Job, leased_job.id)
        assert replacement.status == "running"
        assert all(
            replacement_db.scalar(select(func.count()).select_from(model)) == 0
            for model in (AIOutput, Segment, Speaker)
        )

        monkeypatch.setattr(runner, "run_job", emit_merge)
        runner.process_job(replacement_db, replacement, job_storage, now=at)
        assert replacement.status == "succeeded"
        assert replacement_db.scalar(select(func.count()).select_from(AIOutput)) == 1
        assert replacement_db.scalar(select(func.count()).select_from(Segment)) > 0


def test_summarize_after_losing_claim_preserves_edits(
    db_session: Session,
    leased_job: Job,
    job_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meeting_id = leased_job.meeting_id
    summary = Summary(
        meeting_id=meeting_id,
        status="ready",
        content={"overview": "Tóm tắt đã sửa"},
        ai_content={"overview": "Tóm tắt cũ"},
        version=3,
    )
    item = ActionItem(
        meeting_id=meeting_id, description="Công việc đã sửa", status="open", source="ai", version=2
    )
    db_session.add_all([summary, item])
    db_session.commit()
    summary_id, item_id = summary.id, item.id
    at = BASE_TIME + timedelta(seconds=11)
    artifact = FIXTURES / "summary.json"

    def emit_summary(spec, *, on_stage_done, **kwargs):
        on_stage_done(Stage.SUMMARIZE, artifact)
        return PipelineOutcome({Stage.SUMMARIZE: "succeeded"}, None, artifact, [], {})

    def handoff_before_summary(spec, **kwargs):
        with Session(db_session.get_bind()) as replacement_db:
            assert len(reap_expired_jobs(replacement_db, now=at)) == 1
            assert claim_job(replacement_db, "worker-test", now=at) is not None
        return emit_summary(spec, **kwargs)

    monkeypatch.setattr(runner, "run_job", handoff_before_summary)
    runner.process_job(db_session, leased_job, job_storage, now=BASE_TIME)
    with Session(db_session.get_bind()) as replacement_db:
        replacement = replacement_db.get(Job, leased_job.id)
        assert replacement.status == "running"
        assert replacement_db.scalar(select(func.count()).select_from(AIOutput)) == 0
        assert replacement_db.get(Summary, summary_id).ai_content == {"overview": "Tóm tắt cũ"}
        assert replacement_db.scalar(select(func.count()).select_from(ActionItem)) == 1

        monkeypatch.setattr(runner, "run_job", emit_summary)
        runner.process_job(replacement_db, replacement, job_storage, now=at)
        assert replacement.status == "succeeded"
        assert replacement_db.scalar(select(func.count()).select_from(AIOutput)) == 1
        summary = replacement_db.get(Summary, summary_id)
        item = replacement_db.get(ActionItem, item_id)
        assert (summary.content, summary.version) == ({"overview": "Tóm tắt đã sửa"}, 3)
        assert (item.description, item.version) == ("Công việc đã sửa", 2)


@pytest.mark.parametrize(
    ("failed_stage", "expected"),
    [
        (None, ("succeeded", "ready")),
        (Stage.ASR, ("failed", "failed")),
        (Stage.SUMMARIZE, ("failed", "partial")),
    ],
)
def test_job_and_meeting_terminal_states_are_committed_together(
    db_session: Session,
    leased_job: Job,
    job_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
    failed_stage: Stage | None,
    expected: tuple[str, str],
) -> None:
    job_id, meeting_id = leased_job.id, leased_job.meeting_id
    meeting = db_session.get(Meeting, meeting_id)
    commit = db_session.commit

    def run_pipeline(*args, **kwargs):
        if failed_stage:
            raise PermanentPipelineError(
                ErrorCode.PIPELINE_OUTPUT_INVALID, failed_stage, "Lỗi tổng hợp"
            )
        return PipelineOutcome({}, None, None, [], {})

    def interrupt_terminal_commit() -> None:
        if meeting.status not in {"queued", "processing"}:
            db_session.flush()
            with Session(db_session.get_bind()) as observer:
                assert observer.get(Job, job_id).status == "running"
                assert observer.get(Meeting, meeting_id).status == "processing"
            raise RuntimeError("Ngắt transaction trước commit")
        commit()

    monkeypatch.setattr(runner, "run_job", run_pipeline)
    monkeypatch.setattr(db_session, "commit", interrupt_terminal_commit)
    with pytest.raises(RuntimeError, match="Ngắt transaction"):
        runner.process_job(db_session, leased_job, job_storage, now=BASE_TIME)
    db_session.rollback()

    monkeypatch.setattr(db_session, "commit", commit)
    runner.process_job(db_session, leased_job, job_storage, now=BASE_TIME)
    with Session(db_session.get_bind()) as observer:
        assert (
            observer.get(Job, job_id).status,
            observer.get(Meeting, meeting_id).status,
        ) == expected


def test_success_clears_retry_metadata_from_job_response(
    db_session: Session, leased_job: Job
) -> None:
    retry_at = BASE_TIME + timedelta(seconds=30)
    schedule_retry(db_session, leased_job, retry_at, "ASR_TIMEOUT", "Lỗi tạm thời", now=BASE_TIME)
    scheduled = serialize_job(leased_job)
    assert scheduled.next_run_at == retry_at and scheduled.error.code == "ASR_TIMEOUT"

    replacement = claim_job(db_session, "worker-test", now=retry_at)
    assert replacement is not None
    complete_job(db_session, replacement, now=retry_at)
    finished = serialize_job(replacement)
    assert (
        finished.status == "succeeded" and finished.next_run_at is None and finished.error is None
    )


@pytest.mark.parametrize("fault", ["reap_expired_jobs", "run_retention_cleanup"])
def test_worker_loop_claims_and_finishes_after_maintenance_sql_error(
    db_session: Session,
    leased_job: Job,
    job_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    job_id = leased_job.id
    release_job_on_sigterm(db_session, leased_job, now=BASE_TIME)
    calls = []

    def fail_maintenance(db: Session, **kwargs) -> None:
        calls.append(fault)
        db.execute(text("SELECT 1 / 0"))

    def stop(*args) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(runner, fault, fail_maintenance)
    monkeypatch.setattr(
        runner, "run_job", lambda *args, **kwargs: PipelineOutcome({}, None, None, [], {})
    )
    monkeypatch.setattr(
        "app.db.session.get_session_factory", lambda: lambda: Session(db_session.get_bind())
    )
    monkeypatch.setattr("app.services.storage.get_storage", lambda: job_storage)
    monkeypatch.setattr("signal.signal", lambda *args: None)
    monkeypatch.setattr(runner.time, "sleep", stop)

    with pytest.raises(KeyboardInterrupt):
        runner.run_worker_loop(reaper_interval_sec=0, cleanup_interval_sec=0)

    db_session.expire_all()
    assert calls
    assert db_session.get(Job, job_id).status == "succeeded"


@pytest.mark.parametrize(
    ("previous_status", "persisted_stages", "expected"),
    [
        ("queued", (), "failed"),
        ("queued", ("merge",), "partial"),
        ("queued", ("merge", "summarize"), "ready"),
        ("ready", (), "ready"),
        ("partial", (), "partial"),
    ],
)
def test_reaper_reconciles_meeting_with_durable_stage_results(
    db_session: Session,
    leased_job: Job,
    previous_status: str,
    persisted_stages: tuple[str, ...],
    expected: str,
) -> None:
    job_id, meeting_id = leased_job.id, leased_job.meeting_id
    leased_job.attempt = leased_job.max_attempts
    db_session.get(Meeting, meeting_id).status = previous_status
    db_session.add_all(
        AIOutput(job_id=job_id, meeting_id=meeting_id, stage=stage, payload={})
        for stage in persisted_stages
    )
    db_session.commit()

    at = BASE_TIME + timedelta(seconds=11)
    assert len(reap_expired_jobs(db_session, now=at)) == 1
    with Session(db_session.get_bind()) as observer:
        job = observer.get(Job, job_id)
        meeting = observer.get(Meeting, meeting_id)
        assert (job.status, job.error_code, meeting.status) == ("failed", "LEASE_TIMEOUT", expected)


def test_claim_events_identify_the_only_worker_that_completed_the_job(
    db_session: Session,
    leased_job: Job,
    job_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    job_id = leased_job.id
    release_job_on_sigterm(db_session, leased_job, now=BASE_TIME)
    at = BASE_TIME + timedelta(seconds=61)
    caplog.set_level(logging.INFO, logger="backend.worker")

    def replace_on_first_attempt(spec, **kwargs):
        if spec.attempt == 1:
            with Session(db_session.get_bind()) as other:
                assert len(reap_expired_jobs(other, now=at)) == 1
                assert runner.run_worker_once(other, job_storage, "worker-test", now=at)
        return PipelineOutcome({}, None, None, [], {})

    monkeypatch.setattr(runner, "run_job", replace_on_first_attempt)
    assert runner.run_worker_once(db_session, job_storage, "worker-test", now=BASE_TIME)
    formatter = JSONLogFormatter()
    events = [
        json.loads(formatter.format(record))
        for record in caplog.records
        if getattr(record, "job_id", None) == job_id
    ]
    assert [event["event"] for event in events] == [
        "job_claimed",
        "job_lease_expired",
        "job_claimed",
        "job_succeeded",
        "job_lease_lost",
    ]
    first, expired, replacement, succeeded, lost = events
    assert first["claim_id"] == expired["claim_id"] == lost["claim_id"]
    assert replacement["claim_id"] == succeeded["claim_id"] != first["claim_id"]
    assert [event["attempt"] for event in events] == [1, 1, 2, 2, 1]
    assert {event["worker_id"] for event in events} == {"worker-test"}
    with Session(db_session.get_bind()) as observer:
        job = observer.get(Job, job_id)
        assert (job.status, job.attempt, job.claim_id) == ("succeeded", 2, None)
