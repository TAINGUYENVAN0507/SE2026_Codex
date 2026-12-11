"""Đọc trạng thái hiện hành của artifact từ cơ sở dữ liệu."""

from sqlalchemy import case, func, select
from sqlalchemy.sql import ColumnElement

from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.schemas.meeting import MeetingArtifactsOut
from app.services.retention import ACTIVE_JOB_STATUSES


def meeting_summary_status() -> ColumnElement[str]:
    """Lấy trạng thái tóm tắt cho hàng Meeting của truy vấn bên ngoài."""
    persisted_status = (
        select(Summary.status).where(Summary.meeting_id == Meeting.id).scalar_subquery()
    )
    active_job = (
        select(Job.id)
        .where(Job.meeting_id == Meeting.id, Job.status.in_(ACTIVE_JOB_STATUSES))
        .exists()
    )
    return func.coalesce(
        persisted_status,
        case(
            (active_job, "pending"),
            (Meeting.status.in_(("failed", "partial")), "failed"),
            else_="pending",
        ),
    )


def meeting_diarization_status() -> ColumnElement[str | None]:
    """Chiếu trạng thái từ bản merge đã lưu gần nhất, kể cả khi job mới chưa merge."""
    status = case(
        (AIOutput.payload["diarization_status"].as_string() == "fallback", "fallback"),
        else_="ok",
    )
    return (
        select(status)
        .where(AIOutput.meeting_id == Meeting.id, AIOutput.stage == "merge")
        .order_by(AIOutput.created_at.desc(), AIOutput.id.desc())
        .limit(1)
        .scalar_subquery()
    )


def transcript_read_status(meeting_status: str, diarization_status: str | None) -> str:
    """Quy đổi trạng thái cuộc họp sang trạng thái đọc transcript."""
    if meeting_status in ("ready", "partial") or (
        meeting_status == "processing" and diarization_status is not None
    ):
        return "ready"
    return "failed" if meeting_status == "failed" else "pending"


def meeting_artifact_states(
    meeting_status: str, summary_status: str, diarization_status: str | None
) -> MeetingArtifactsOut:
    """Ghép trạng thái đọc với trạng thái của các bản đã lưu."""
    transcript_status = transcript_read_status(meeting_status, diarization_status)
    return MeetingArtifactsOut(
        transcript=transcript_status,
        diarization=(diarization_status or "ok")
        if transcript_status == "ready"
        else transcript_status,
        summary=summary_status,
    )


def read_segment_flags(value: object) -> list[str]:
    """Đọc cờ hiện tại và các dạng JSON cũ từng được lưu cho đoạn thoại."""
    if isinstance(value, dict):
        value = value.get("flags", list(value))
    return [flag for flag in value if isinstance(flag, str)] if isinstance(value, list) else []
