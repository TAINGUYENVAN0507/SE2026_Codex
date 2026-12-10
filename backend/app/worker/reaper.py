"""Quản lý lease, heartbeat và reaper thu hồi job bị treo hoặc quá hạn lease (BE-08).

Quy ước:
- lease_duration: 60 s
- heartbeat_interval: 15 s
- reaper_interval: 30 s
- Khi reaper phát hiện job RUNNING có locked_until < now (hết lease):
  - Nếu attempt < max_attempts: đưa về 'queued', tăng attempt thêm 1, giải phóng khóa.
  - Nếu attempt >= max_attempts: chuyển sang 'failed' với mã lỗi 'LEASE_TIMEOUT'.
- Khi worker nhận SIGTERM (graceful shutdown):
  - Trả lease đưa job về 'queued', KHÔNG tăng attempt.
- Mọi hàm đều hỗ trợ tham số clock `now` để dễ dàng kiểm thử với clock giả.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.worker.queue import JobClaim, JobStatus, lock_job_claim, transition_job_status
from app.worker.queue import LeaseLostError as LeaseLostError

logger = logging.getLogger("backend.worker.reaper")

DEFAULT_LEASE_SEC = 60
DEFAULT_HEARTBEAT_SEC = 15
DEFAULT_REAPER_INTERVAL_SEC = 30


def heartbeat_job(
    db: Session,
    job: Job,
    lease_duration_sec: int = DEFAULT_LEASE_SEC,
    now: datetime | None = None,
    worker_id: str | None = None,
    *,
    claim: JobClaim | None = None,
) -> None:
    """Cập nhật heartbeat cho job đang chạy và gia hạn thời hạn lease.

    Chỉ gia hạn nếu job còn thuộc lượt claim hiện hành.
    Nếu mất lease (rowcount == 0), ném LeaseLostError để dừng job ngay lập tức.
    """
    current_time = now or datetime.now(UTC)
    worker = worker_id if worker_id is not None else job.locked_by
    active_claim = claim or JobClaim(job.id, worker, job.claim_id)

    new_locked_until = current_time + timedelta(seconds=lease_duration_sec)

    stmt = (
        update(Job)
        .where(active_claim.matches())
        .values(
            heartbeat_at=current_time,
            locked_until=new_locked_until,
            updated_at=current_time,
        )
    )
    res = db.execute(stmt)
    if res.rowcount == 0:
        db.rollback()
        logger.warning(
            "Job %s đã mất lease (worker=%s).",
            active_claim.job_id,
            active_claim.worker_id,
        )
        raise LeaseLostError(f"Job {active_claim.job_id} lease was lost")

    db.commit()


def reap_expired_jobs(
    db: Session,
    now: datetime | None = None,
) -> list[Job]:
    """Tìm và xử lý các job đang chạy nhưng đã hết hạn lease (worker chết giữa chừng).

    Trả về danh sách các job đã được thu hồi và cập nhật.
    """
    current_time = now or datetime.now(UTC)

    stmt = (
        select(Job)
        .where(Job.status == JobStatus.RUNNING.value, Job.locked_until < current_time)
        .order_by(Job.id)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    expired_jobs = db.execute(stmt).scalars().all()
    reaped: list[Job] = []

    for job in expired_jobs:
        lease_event = {
            "event": "job_lease_expired",
            "job_id": job.id,
            "meeting_id": job.meeting_id,
            "worker_id": job.locked_by,
            "claim_id": job.claim_id,
            "attempt": job.attempt,
        }
        if job.can_retry:
            logger.warning(
                "Job %s hết hạn lease (locked_until=%s), đưa về queued và tăng attempt %d -> %d",
                job.id,
                job.locked_until,
                job.attempt,
                job.attempt + 1,
                extra={**lease_event, "status": "queued"},
            )
            job.attempt += 1
            transition_job_status(job, JobStatus.QUEUED, now=current_time)
            reaped.append(job)
        else:
            logger.error(
                "Job %s hết hạn lease và đã đạt số lần thử tối đa (%d/%d), chuyển sang failed",
                job.id,
                job.attempt,
                job.max_attempts,
                extra={**lease_event, "status": "failed", "error_code": "LEASE_TIMEOUT"},
            )
            transition_job_status(job, JobStatus.FAILED, now=current_time)
            job.error_code = "LEASE_TIMEOUT"
            job.error_message = (
                f"Job vượt quá thời gian lease ({DEFAULT_LEASE_SEC}s) và đã thử tối đa "
                f"{job.max_attempts} lần"
            )
            _reconcile_meeting(db, job, current_time)
            reaped.append(job)

    if reaped:
        db.commit()

    return reaped


def _reconcile_meeting(db: Session, job: Job, now: datetime) -> None:
    """Phản ánh kết quả đã commit khi job hết lượt vì mất lease."""
    meeting = db.get(Meeting, job.meeting_id)
    if meeting is None:
        return
    stages = set(
        db.scalars(
            select(AIOutput.stage)
            .where(AIOutput.job_id == job.id, AIOutput.stage.in_(("merge", "summarize")))
            .execution_options(autoflush=False)
        )
    )
    if "summarize" in stages:
        meeting.status = "ready"
    elif "merge" in stages:
        meeting.status = "partial"
    elif meeting.status not in {"ready", "partial"}:
        meeting.status = "failed"
    meeting.updated_at = now


def release_job_on_sigterm(
    db: Session,
    job: Job,
    now: datetime | None = None,
    *,
    claim: JobClaim | None = None,
) -> None:
    """Xử lý khi worker nhận SIGTERM: đưa job về queued mà KHÔNG tăng attempt."""
    current_time = now or datetime.now(UTC)
    active_claim = claim or JobClaim(job.id, job.locked_by, job.claim_id)
    lock_job_claim(db, active_claim)
    transition_job_status(job, JobStatus.QUEUED, now=current_time)
    db.commit()
    logger.info(
        "Worker nhận SIGTERM: giải phóng job %s về queued mà không tăng attempt",
        active_claim.job_id,
    )
