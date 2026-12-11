"""Router cho thông tin bản ghi gỡ băng (Transcript) của cuộc họp."""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    status,
)
from fastapi import (
    Path as FastApiPath,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.errors import APIError
from app.db.models.meeting import Meeting
from app.db.models.transcript import Segment, Speaker
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.transcript import (
    SpeakerOut,
    TranscriptOut,
    TranscriptSegmentOut,
)
from app.services.meetings.artifact_reads import meeting_diarization_status, transcript_read_status

router = APIRouter()


@router.get(
    "/{meeting_id}/transcript",
    response_model=TranscriptOut,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"model": ErrorResponse, "description": "Không tìm thấy cuộc họp"},
    },
    summary="Lấy transcript của cuộc họp",
)
def get_meeting_transcript(
    meeting_id: Annotated[str, FastApiPath(description="UUID của cuộc họp")],
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> TranscriptOut:
    """Trả về dữ liệu transcript của cuộc họp từ cơ sở dữ liệu."""
    row = db.execute(
        select(Meeting, meeting_diarization_status()).where(
            Meeting.id == meeting_id, Meeting.owner_id == current_user.id
        )
    ).one_or_none()
    if row is None:
        raise APIError(
            code="MEETING_NOT_FOUND",
            message="Không tìm thấy cuộc họp được yêu cầu.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    meeting, diarization_status = row
    transcript_status = transcript_read_status(meeting.status, diarization_status)
    if transcript_status == "ready":
        speakers = (
            db.execute(
                select(Speaker)
                .where(Speaker.meeting_id == meeting.id)
                .order_by(Speaker.created_at.asc())
            )
            .scalars()
            .all()
        )

        segments = (
            db.execute(
                select(Segment).where(Segment.meeting_id == meeting.id).order_by(Segment.idx.asc())
            )
            .scalars()
            .all()
        )

        speaker_stats: dict[str, dict[str, float | int]] = {
            spk.id: {"count": 0, "time": 0.0} for spk in speakers
        }
        for seg in segments:
            if seg.speaker_id and seg.speaker_id in speaker_stats:
                speaker_stats[seg.speaker_id]["count"] += 1
                dur = max(0.0, (seg.end_sec or 0.0) - (seg.start_sec or 0.0))
                speaker_stats[seg.speaker_id]["time"] += dur

        speakers_out = [
            SpeakerOut(
                id=spk.id,
                meeting_id=spk.meeting_id,
                label=spk.label,
                default_name=spk.default_name,
                display_name=spk.display_name,
                is_edited=spk.display_name != spk.default_name,
                color_index=idx % 10,
                segment_count=int(speaker_stats[spk.id]["count"]),
                speaking_time_sec=round(float(speaker_stats[spk.id]["time"]), 2),
                version=spk.version,
            )
            for idx, spk in enumerate(speakers)
        ]
        segments_out = [
            TranscriptSegmentOut(
                id=seg.id,
                index=seg.idx,
                start_sec=seg.start_sec,
                end_sec=seg.end_sec,
                speaker_id=seg.speaker_id,
                ai_speaker_id=seg.ai_speaker_id,
                text=seg.text,
                ai_text=seg.ai_text,
                is_edited=seg.text != seg.ai_text or seg.speaker_id != seg.ai_speaker_id,
                confidence=seg.confidence,
                flags=list(seg.flags.keys())
                if isinstance(seg.flags, dict)
                else (list(seg.flags) if isinstance(seg.flags, list) else []),
                version=seg.version,
                updated_at=seg.updated_at,
            )
            for seg in segments
        ]
        return TranscriptOut(
            status="ready",
            diarization_status=diarization_status or "ok",
            speakers=speakers_out,
            segments=segments_out,
        )

    return TranscriptOut(
        status=transcript_status,
        diarization_status=transcript_status,
        speakers=[],
        segments=[],
    )
