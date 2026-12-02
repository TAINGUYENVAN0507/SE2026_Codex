"""Chặn chỉnh sửa sẽ bị job chạy lại transcript ghi đè (BE-10, BE-16)."""

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.job import Job


def ensure_transcript_edit_is_safe(db: Session, meeting_id: str) -> None:
    """Từ chối sửa khi job đang hoạt động sẽ ghi lại transcript."""
    active_job = db.execute(
        select(Job.id)
        .where(
            Job.meeting_id == meeting_id,
            Job.status.in_(("queued", "running", "retry_scheduled")),
            or_(Job.from_stage.is_(None), Job.from_stage != "summarize"),
        )
        .limit(1)
    ).scalar_one_or_none()
    if active_job is not None:
        raise APIError(
            code="JOB_ALREADY_ACTIVE",
            message="Cuộc họp đang có tiến trình ghi lại transcript.",
            status_code=status.HTTP_409_CONFLICT,
        )
