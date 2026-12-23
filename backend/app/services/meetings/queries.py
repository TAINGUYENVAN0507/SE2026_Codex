"""Truy vấn và chuyển đổi dữ liệu đọc cho Meeting (tách khỏi controller, BE-05, BE-12)."""

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.selectable import ScalarSelect

from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.transcript import Segment, Speaker
from app.schemas.meeting import MeetingArtifactsOut, MeetingDetailOut, MeetingOut, SpeakerOut
from app.services.audio_metadata import audio_extension, audio_media_type
from app.services.meetings.access import Access
from app.services.meetings.artifact_reads import (
    meeting_artifact_states,
    meeting_diarization_status,
    meeting_summary_status,
)
from app.services.retention import is_audio_retention_expired
from app.services.storage import Storage, get_storage

_UNSET_JOB = object()
LATEST_JOB_ORDER_BY = (Job.created_at.desc(), Job.id.desc())
SPEAKER_READ_ORDER_BY = (Speaker.created_at.asc(), Speaker.id.asc())


def escape_like_wildcards(text: str) -> str:
    """Escape các ký tự đặc biệt của LIKE/ILIKE: \\, %, _."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_latest_job_for_meeting(db: Session, meeting_id: str) -> Job | None:
    """Lấy job mới nhất của một cuộc họp theo thứ tự nhất quán toàn hệ thống."""
    return db.execute(
        select(Job).where(Job.meeting_id == meeting_id).order_by(*LATEST_JOB_ORDER_BY).limit(1)
    ).scalar_one_or_none()


def load_latest_jobs_by_meeting(db: Session, meeting_ids: list[str]) -> dict[str, Job]:
    """Lấy job mới nhất của tất cả cuộc họp trong danh sách bằng một truy vấn duy nhất."""
    if not meeting_ids:
        return {}

    ranked_jobs = (
        select(
            Job.id.label("job_id"),
            func.row_number()
            .over(
                partition_by=Job.meeting_id,
                order_by=LATEST_JOB_ORDER_BY,
            )
            .label("rn"),
        )
        .where(Job.meeting_id.in_(meeting_ids))
        .subquery()
    )
    latest_jobs = (
        db.execute(
            select(Job)
            .join(ranked_jobs, Job.id == ranked_jobs.c.job_id)
            .where(ranked_jobs.c.rn == 1)
        )
        .scalars()
        .all()
    )
    return {job.meeting_id: job for job in latest_jobs}


def speaker_count_column() -> ScalarSelect[int]:
    """Cột con đếm speaker của Meeting đang chọn. Gắn vào câu SELECT Meeting sẵn có, nên
    không thêm lượt truy vấn (ngân sách truy vấn của route đọc, AD-018)."""
    return (
        select(func.count(Speaker.id))
        .where(Speaker.meeting_id == Meeting.id)
        .correlate(Meeting)
        .scalar_subquery()
    )


def _resolve_audio_size(
    meeting: Meeting,
    clean_ext: str,
    storage: Storage | None,
) -> int | None:
    """Lấy kích thước tệp audio qua storage (stat) mà không mở file."""
    if not meeting.audio_path or is_audio_retention_expired(meeting.retention_until):
        return None
    active_storage = storage if storage is not None else get_storage()
    return active_storage.get_audio_size(meeting.id, clean_ext, meeting.audio_path)


def serialize_meeting_summary(
    meeting: Meeting,
    db: Session,
    latest_job: Job | None | object = _UNSET_JOB,
    storage: Storage | None = None,
    speaker_count: int | None | object = _UNSET_JOB,
    *,
    artifacts: MeetingArtifactsOut | None = None,
    access: Access = "owner",
    owner_name: str | None = None,
) -> MeetingOut:
    """Chuyển đổi một thực thể Meeting trong DB sang schema MeetingOut.

    Route đọc truyền sẵn job mới nhất, số speaker và trạng thái artifact (lấy cùng câu truy vấn
    Meeting) để tránh N+1; không truyền thì hàm tự truy vấn cho cuộc họp này.
    """
    resolved_job: Job | None
    if latest_job is _UNSET_JOB:
        resolved_job = get_latest_job_for_meeting(db, meeting.id)
    else:
        resolved_job = latest_job if isinstance(latest_job, Job) else None
    if speaker_count is _UNSET_JOB:
        speaker_count = db.scalar(
            select(func.count(Speaker.id)).where(Speaker.meeting_id == meeting.id)
        )

    clean_ext = audio_extension(meeting.audio_path)
    mime_type = audio_media_type(clean_ext)

    if artifacts is None:
        summary_status, diarization_status = db.execute(
            select(meeting_summary_status(), meeting_diarization_status())
            .select_from(Meeting)
            .where(Meeting.id == meeting.id)
        ).one()
        artifacts = meeting_artifact_states(meeting.status, summary_status, diarization_status)

    size_bytes = _resolve_audio_size(meeting, clean_ext, storage)

    return MeetingOut(
        id=meeting.id,
        title=meeting.title,
        source=meeting.source,  # type: ignore[arg-type]
        status=meeting.status,  # type: ignore[arg-type]
        language="vi",
        meeting_date=meeting.meeting_date,
        duration_sec=meeting.duration_sec,
        num_speakers_hint=meeting.num_speakers_hint,
        speaker_count=(
            speaker_count
            if artifacts.transcript == "ready" and isinstance(speaker_count, int)
            else None
        ),
        audio={
            "available": size_bytes is not None,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "retention_until": meeting.retention_until,
        },
        artifacts=artifacts,
        warnings=[],
        latest_job_id=resolved_job.id if resolved_job else None,
        latest_job_status=resolved_job.status if resolved_job else None,
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
        version=meeting.version,
        access=access,
        owner_name=owner_name if access == "viewer" else None,
    )


def serialize_meeting_detail(
    meeting: Meeting,
    db: Session,
    storage: Storage | None = None,
    *,
    artifacts: MeetingArtifactsOut | None = None,
    access: Access = "owner",
    owner_name: str | None = None,
) -> MeetingDetailOut:
    """Tạo đối tượng MeetingDetailOut từ model Meeting."""
    from app.api.v1.jobs import serialize_job

    latest_job = get_latest_job_for_meeting(db, meeting.id)

    duration_expr = case(
        (Segment.end_sec > Segment.start_sec, Segment.end_sec - Segment.start_sec),
        else_=0.0,
    )
    speaker_rows = db.execute(
        select(
            Speaker,
            func.count(Segment.id).label("segment_count"),
            func.coalesce(func.sum(duration_expr), 0.0).label("speaking_time"),
        )
        .outerjoin(Segment, Segment.speaker_id == Speaker.id)
        .where(Speaker.meeting_id == meeting.id)
        .group_by(Speaker.id, Speaker.created_at)
        .order_by(*SPEAKER_READ_ORDER_BY)
    ).all()

    speakers_out = [
        SpeakerOut(
            id=spk.id,
            meeting_id=spk.meeting_id,
            label=spk.label,
            default_name=spk.default_name,
            display_name=spk.display_name,
            is_edited=False if access == "viewer" else spk.display_name != spk.default_name,
            color_index=idx % 10,
            segment_count=int(seg_count),
            speaking_time_sec=round(float(spk_time), 2),
            version=spk.version,
        )
        for idx, (spk, seg_count, spk_time) in enumerate(speaker_rows)
    ]

    job_out = serialize_job(latest_job) if latest_job else None
    meeting_summary = serialize_meeting_summary(
        meeting,
        db,
        latest_job=latest_job,
        storage=storage,
        speaker_count=len(speakers_out),
        artifacts=artifacts,
        access=access,
        owner_name=owner_name,
    )
    return MeetingDetailOut(
        **meeting_summary.model_dump(),
        latest_job=job_out,
        speakers=speakers_out,
    )
