"""Truy vấn và chuyển đổi dữ liệu đọc cho Meeting (tách khỏi controller, BE-05, BE-12)."""

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.selectable import ScalarSelect

from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.schemas.meeting import MeetingDetailOut, MeetingOut, SpeakerOut
from app.services.storage import Storage, get_storage

_UNSET_JOB = object()
LATEST_JOB_ORDER_BY = (Job.created_at.desc(), Job.id.desc())


def escape_like_wildcards(text: str) -> str:
    """Escape các ký tự đặc biệt của LIKE/ILIKE: \\, %, _."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_latest_job_for_meeting(db: Session, meeting_id: str) -> Job | None:
    """Lấy job mới nhất của một cuộc họp theo thứ tự nhất quán toàn hệ thống."""
    return (
        db.execute(select(Job).where(Job.meeting_id == meeting_id).order_by(*LATEST_JOB_ORDER_BY))
        .scalars()
        .first()
    )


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


def summary_status_column() -> ScalarSelect[str]:
    """Cột con lấy trạng thái bản tóm tắt đã lưu (ready, disabled, ...) của Meeting đang chọn."""
    return (
        select(Summary.status)
        .where(Summary.meeting_id == Meeting.id)
        .correlate(Meeting)
        .limit(1)
        .scalar_subquery()
    )


def _resolve_audio_size(
    meeting: Meeting,
    clean_ext: str,
    storage: Storage | None,
) -> int | None:
    """Lấy kích thước tệp audio qua storage (stat) mà không mở file."""
    if not meeting.audio_path:
        return None
    active_storage = storage if storage is not None else get_storage()
    return active_storage.get_audio_size(meeting.id, clean_ext, meeting.audio_path)


def serialize_meeting_summary(
    meeting: Meeting,
    db: Session,
    latest_job: Job | None | object = _UNSET_JOB,
    storage: Storage | None = None,
    speaker_count: int | None | object = _UNSET_JOB,
    stored_summary_status: str | None | object = _UNSET_JOB,
) -> MeetingOut:
    """Chuyển đổi một thực thể Meeting trong DB sang schema MeetingOut.

    Route đọc truyền sẵn job mới nhất, số speaker và trạng thái tóm tắt (lấy cùng câu truy vấn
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
    if stored_summary_status is _UNSET_JOB:
        stored_summary_status = db.scalar(
            select(Summary.status).where(Summary.meeting_id == meeting.id).limit(1)
        )

    clean_ext = (
        meeting.audio_path.rsplit(".", 1)[-1].lower()
        if meeting.audio_path and "." in meeting.audio_path
        else "wav"
    )
    mime_type = "audio/mpeg" if clean_ext == "mp3" else f"audio/{clean_ext}"

    transcript_status = "pending"
    diarization_status = "pending"
    summary_status = "pending"
    has_transcript = meeting.status in ("ready", "partial")
    if has_transcript:
        transcript_status = "ready"
        diarization_status = "ok"
        if meeting.status == "partial":
            summary_status = "failed"
        elif isinstance(stored_summary_status, str):
            # Trạng thái thật của bản tóm tắt: disabled khi chưa bật LLM, insufficient_content
            # khi transcript quá ngắn. Trước đây mọi cuộc họp ready đều báo "ready".
            summary_status = stored_summary_status
        else:
            summary_status = "ready"
    elif meeting.status == "failed":
        transcript_status = "failed"
        diarization_status = "failed"
        summary_status = "failed"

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
        speaker_count=speaker_count if has_transcript and isinstance(speaker_count, int) else None,
        audio={
            "available": size_bytes is not None,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "retention_until": meeting.retention_until,
        },
        artifacts={
            "transcript": transcript_status,
            "diarization": diarization_status,
            "summary": summary_status,
        },
        warnings=[],
        latest_job_id=resolved_job.id if resolved_job else None,
        latest_job_status=resolved_job.status if resolved_job else None,
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
        version=meeting.version,
    )


def serialize_meeting_detail(
    meeting: Meeting,
    db: Session,
    storage: Storage | None = None,
    stored_summary_status: str | None | object = _UNSET_JOB,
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
        .order_by(Speaker.created_at.asc())
    ).all()

    speakers_out = [
        SpeakerOut(
            id=spk.id,
            meeting_id=spk.meeting_id,
            label=spk.label,
            default_name=spk.default_name,
            display_name=spk.display_name,
            is_edited=spk.display_name != spk.default_name,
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
        stored_summary_status=stored_summary_status,
    )
    return MeetingDetailOut(
        **meeting_summary.model_dump(),
        latest_job=job_out,
        speakers=speakers_out,
    )
