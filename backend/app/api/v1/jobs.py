"""Router cho resource Jobs theo hợp đồng REST API v0."""

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Header,
    Response,
    status,
)
from fastapi import (
    Path as FastApiPath,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.errors import APIError
from app.core.validators import validate_idempotency_key
from app.db.models.edit_event import EditEvent
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.transcript import Segment
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.job import JobErrorOut, JobOut, JobRetryCreate
from app.services.idempotency import IdempotencyCheckResult, IdempotencyService
from app.services.meetings.locking import acquire_meeting_lock
from app.services.meetings.queries import get_latest_job_for_meeting
from app.services.retention import is_audio_retention_expired
from app.services.storage import Storage, get_storage

logger = logging.getLogger("app.jobs")

router = APIRouter(
    prefix="/jobs",
    tags=["Jobs"],
    dependencies=[Depends(get_current_user)],
)

meeting_jobs_router = APIRouter()


def _release_idempotency_key(
    db: Session,
    idempotency_service: IdempotencyService | None,
    idem_res: IdempotencyCheckResult | None,
) -> None:
    """Giải phóng Idempotency-Key khi yêu cầu bị từ chối trước lúc tạo job."""
    if idempotency_service and idem_res and idem_res.record_id:
        idempotency_service.fail(session=db, record_id=idem_res.record_id)
        db.commit()


def serialize_job(job: Job) -> JobOut:
    """Chuyển đổi một thực thể Job trong DB sang schema JobOut."""
    job_error = (
        JobErrorOut(
            code=job.error_code,
            message=job.error_message or "",
            retryable=job.status == "retry_scheduled" or job.can_retry,
            stage=job.stage,
        )
        if job.error_code
        else None
    )
    return JobOut(
        id=job.id,
        meeting_id=job.meeting_id,
        status=job.status,  # type: ignore[arg-type]
        stage=job.stage,  # type: ignore[arg-type]
        from_stage=job.from_stage,  # type: ignore[arg-type]
        progress=job.progress,
        stages=job.stage_status or {},
        attempt=job.attempt,
        max_attempts=job.max_attempts,
        next_run_at=job.next_run_at,
        error=job_error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@router.get(
    "/{job_id}",
    response_model=JobOut,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"model": ErrorResponse, "description": "Không tìm thấy job"},
    },
    summary="Lấy trạng thái tiến trình xử lý",
)
def get_job(
    job_id: Annotated[str, FastApiPath(description="UUID của job cần lấy trạng thái")],
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    """Trả về trạng thái tiến trình job từ cơ sở dữ liệu.

    Nếu hết hạn chờ khóa khi lưu tóm tắt, job có `error.code=SUMMARY_LOCK_TIMEOUT`
    và `error.stage=summarize`. Trong trạng thái `retry_scheduled`, `next_run_at`
    cho biết lúc worker có thể thử lưu lại. Khi đã hết số lượt, job chuyển `failed`.
    """
    job = db.execute(
        select(Job)
        .join(Meeting, Meeting.id == Job.meeting_id)
        .where(Job.id == job_id, Meeting.owner_id == current_user.id)
    ).scalar_one_or_none()
    if not job:
        raise APIError(
            code="NOT_FOUND",
            message="Không tìm thấy tiến trình xử lý.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return serialize_job(job)


@meeting_jobs_router.post(
    "/{meeting_id}/jobs",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        503: {
            "model": ErrorResponse,
            "description": "SERVICE_UNAVAILABLE: hết hạn chờ khóa; thử lại sau Retry-After",
            "headers": {
                "Retry-After": {"schema": {"type": "string"}, "description": "Số giây chờ"}
            },
        },
        404: {"model": ErrorResponse, "description": "Không tìm thấy cuộc họp hoặc tệp âm thanh"},
        409: {
            "model": ErrorResponse,
            "description": (
                "JOB_ALREADY_ACTIVE: job đang chạy; "
                "JOB_ALREADY_SUCCEEDED: job đã thành công; "
                "HAS_USER_EDITS: transcript đã được sửa"
            ),
        },
        410: {"model": ErrorResponse, "description": "Tệp âm thanh đã hết hạn lưu trữ"},
        422: {"model": ErrorResponse, "description": "Idempotency-Key đã dùng cho nội dung khác"},
    },
    summary="Chạy lại tiến trình xử lý cho cuộc họp",
)
@meeting_jobs_router.post(
    "/{meeting_id}/retry",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
    include_in_schema=False,
)
def retry_meeting_job(
    meeting_id: Annotated[str, FastApiPath(description="UUID của cuộc họp")],
    payload: JobRetryCreate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)] = None,
) -> JobOut:
    """Chạy lại tiến trình xử lý từ một stage nhất định (hoặc chạy lại toàn bộ)."""
    cleaned_idem_key = validate_idempotency_key(idempotency_key, required=False)

    meeting = acquire_meeting_lock(
        db, select(Meeting).where(Meeting.id == meeting_id).with_for_update()
    )
    if not meeting or meeting.owner_id != current_user.id:
        raise APIError(
            code="MEETING_NOT_FOUND",
            message="Không tìm thấy cuộc họp được yêu cầu.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # 1. Kiểm tra tính idempotent nếu có Idempotency-Key
    idempotency_service = None
    idem_res = None
    if cleaned_idem_key:
        idempotency_service = IdempotencyService()
        endpoint_str = f"/api/v1/meetings/{meeting_id}/jobs"
        request_hash = hashlib.sha256(
            json.dumps(payload.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode(
                "utf-8"
            )
        ).hexdigest()
        idem_res = idempotency_service.check_or_start(
            session=db,
            user_id=current_user.id,
            key=cleaned_idem_key,
            endpoint=endpoint_str,
            request_hash=request_hash,
        )
        if idem_res.is_replayed:
            response.headers["Idempotent-Replayed"] = "true"
            if idem_res.response_code:
                response.status_code = idem_res.response_code
            return JobOut.model_validate(idem_res.response_body)
        db.commit()

        # Commit key nhả khóa; đọc lại trạng thái mới nhất trước khi kiểm bản sửa và tạo job.
        try:
            meeting = acquire_meeting_lock(
                db,
                select(Meeting)
                .where(Meeting.id == meeting_id, Meeting.owner_id == current_user.id)
                .with_for_update(),
            )
        except APIError:
            _release_idempotency_key(db, idempotency_service, idem_res)
            raise
        if meeting is None:
            _release_idempotency_key(db, idempotency_service, idem_res)
            raise APIError(
                code="MEETING_NOT_FOUND",
                message="Không tìm thấy cuộc họp được yêu cầu.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    # 2. Đang có job queued hoặc running (hoặc retry_scheduled) thì 409 JOB_ALREADY_ACTIVE kèm job
    active_job = db.execute(
        select(Job).where(
            Job.meeting_id == meeting.id,
            Job.status.in_(["queued", "running", "retry_scheduled"]),
        )
    ).scalar_one_or_none()
    if active_job:
        active_job_out = serialize_job(active_job)
        _release_idempotency_key(db, idempotency_service, idem_res)
        raise APIError(
            code="JOB_ALREADY_ACTIVE",
            message="Cuộc họp hiện đang có một tiến trình xử lý đang chạy.",
            status_code=status.HTTP_409_CONFLICT,
            details={"job": active_job_out.model_dump(mode="json")},
        )

    # 3. Job gần nhất đã thành công mà gửi lại cùng yêu cầu thì 409 JOB_ALREADY_SUCCEEDED
    latest_job = get_latest_job_for_meeting(db, meeting.id)
    if (
        latest_job
        and latest_job.status == "succeeded"
        and (payload.from_stage is None or payload.from_stage == latest_job.from_stage)
    ):
        _release_idempotency_key(db, idempotency_service, idem_res)
        raise APIError(
            code="JOB_ALREADY_SUCCEEDED",
            message="Cuộc họp đã được xử lý thành công.",
            status_code=status.HTTP_409_CONFLICT,
        )

    # 4. Chạy lại từ asr/diarize khi người dùng đã sửa transcript -> 409 HAS_USER_EDITS
    if payload.from_stage in (None, "preprocess", "vad", "asr", "diarize", "merge"):
        has_user_edits = (
            db.execute(
                select(Segment).where(
                    Segment.meeting_id == meeting.id,
                    (Segment.text != Segment.ai_text)
                    | (Segment.speaker_id != Segment.ai_speaker_id),
                )
            ).first()
            is not None
            or db.execute(
                select(EditEvent).where(
                    EditEvent.meeting_id == meeting.id,
                    EditEvent.entity_type.in_(["segment", "speaker"]),
                )
            ).first()
            is not None
        )

        if has_user_edits:
            _release_idempotency_key(db, idempotency_service, idem_res)
            raise APIError(
                code="HAS_USER_EDITS",
                message="Cuộc họp đã có chỉnh sửa thủ công, không thể chạy lại từ đầu.",
                status_code=status.HTTP_409_CONFLICT,
            )

    # 4b. Mọi stage ngoài summarize đều cần tệp âm thanh còn hạn và còn trong storage
    if payload.from_stage != "summarize":
        if is_audio_retention_expired(meeting.retention_until):
            _release_idempotency_key(db, idempotency_service, idem_res)
            raise APIError(
                code="AUDIO_EXPIRED",
                message="Tệp âm thanh đã hết hạn lưu trữ và đã được dọn dẹp.",
                status_code=status.HTTP_410_GONE,
            )
        if (
            not meeting.audio_path
            or storage.resolve_audio_file(meeting.id, meeting.audio_path) is None
        ):
            _release_idempotency_key(db, idempotency_service, idem_res)
            raise APIError(
                code="AUDIO_NOT_FOUND",
                message="Không tìm thấy tệp âm thanh của cuộc họp.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    # 5. Khởi tạo trạng thái stages và progress
    all_stages = ["preprocess", "vad", "asr", "diarize", "merge", "summarize"]
    stage_status = {stg: "queued" for stg in all_stages}
    initial_progress = 0.0
    start_stage = payload.from_stage or "preprocess"

    if payload.from_stage and payload.from_stage in all_stages:
        from_idx = all_stages.index(payload.from_stage)
        for i in range(from_idx):
            stage_status[all_stages[i]] = "succeeded"
        initial_progress = from_idx / len(all_stages)

    now = datetime.now(UTC)
    new_job = Job(
        id=str(uuid.uuid4()),
        meeting_id=meeting.id,
        status="queued",
        stage=start_stage,
        from_stage=payload.from_stage,
        stage_status=stage_status,
        progress=initial_progress,
        attempt=1,
        max_attempts=3,
        created_at=now,
        updated_at=now,
    )
    db.add(new_job)
    if meeting.status not in {"ready", "partial"}:
        meeting.status = "processing"
    meeting.updated_at = now

    try:
        db.commit()
        logger.info(
            "Job %s đã được tạo lại cho cuộc họp %s",
            new_job.id,
            meeting.id,
            extra={
                "event": "job_created",
                "job_id": new_job.id,
                "meeting_id": meeting.id,
                "stage": new_job.stage,
                "attempt": new_job.attempt,
                "status": "queued",
            },
        )
    except IntegrityError as exc:
        db.rollback()
        _release_idempotency_key(db, idempotency_service, idem_res)
        active_job = db.execute(
            select(Job).where(
                Job.meeting_id == meeting.id,
                Job.status.in_(["queued", "running", "retry_scheduled"]),
            )
        ).scalar_one_or_none()
        raise APIError(
            code="JOB_ALREADY_ACTIVE",
            message="Cuộc họp hiện đang có một tiến trình xử lý đang chạy.",
            status_code=status.HTTP_409_CONFLICT,
            details={
                "job": serialize_job(active_job).model_dump(mode="json") if active_job else None
            },
        ) from exc

    job_out = serialize_job(new_job)

    if idempotency_service and idem_res and idem_res.record_id:
        idempotency_service.complete(
            session=db,
            record_id=idem_res.record_id,
            response_code=status.HTTP_202_ACCEPTED,
            response_body=job_out.model_dump(mode="json"),
        )
        db.commit()

    return job_out
