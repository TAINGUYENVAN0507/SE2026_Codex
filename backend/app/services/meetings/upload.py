"""Nghiệp vụ tải lên tệp âm thanh và khởi tạo cuộc họp (AD-018, BE-12)."""

import hashlib
import json
import logging
import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.db.models.failed_upload import FailedUploadCleanup
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.schemas.meeting import MeetingCreateOut
from app.services.audio_validator import probe_audio, validate_extension_and_mime
from app.services.idempotency import IdempotencyService
from app.services.storage import Storage, StorageError
from app.services.storage.base import FileTooLargeError

logger = logging.getLogger(__name__)

MeetingSource = Literal["upload", "recording"]
UPLOAD_HASH_CHUNK_BYTES = 1024 * 1024


def _file_too_large() -> APIError:
    return APIError(
        code="FILE_TOO_LARGE",
        message="Dung lượng tệp âm thanh vượt quá giới hạn cho phép.",
        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
    )


def _get_probe_fn():
    """Hỗ trợ kiểm thử khi monkeypatch ở app.api.v1.meetings hoặc app.services.meetings.upload."""
    try:
        import app.api.v1.meetings as m

        if hasattr(m, "probe_audio"):
            return m.probe_audio
    except Exception:
        pass
    return probe_audio


def _discard_upload(
    db: Session,
    storage: Storage,
    meeting_id: str,
    user_id: str,
    idempotency_service: IdempotencyService,
    record_id: str | None,
) -> None:
    """Giữ lỗi upload ban đầu và nhả key kể cả khi còn tệp cần dọn."""
    cleanup_pending = False
    try:
        storage.delete_meeting_files(meeting_id)
    except StorageError:
        cleanup_pending = True
        logger.warning("Dọn tệp upload chưa hoàn tất: meeting_id=%s", meeting_id)

    if not cleanup_pending and not record_id:
        return
    try:
        if cleanup_pending:
            # Giữ chủ sở hữu nếu tài khoản còn tồn tại để DELETE /auth/me dọn được tệp.
            owner_id = db.scalar(
                select(User.id).where(User.id == user_id).with_for_update(read=True, key_share=True)
            )
            db.add(FailedUploadCleanup(meeting_id=meeting_id, owner_id=owner_id))
        if record_id:
            idempotency_service.fail(session=db, record_id=record_id)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.error(
            "Không lưu được kết quả dọn upload: meeting_id=%s",
            meeting_id,
            extra={"event": "upload_cleanup_state_write_failed", "meeting_id": meeting_id},
        )


def handle_meeting_upload(
    db: Session,
    storage: Storage,
    file: UploadFile,
    user_id: str,
    idempotency_key: str,
    title: str | None = None,
    source: MeetingSource = "upload",
    num_speakers: int | None = None,
    meeting_date: str | None = None,
) -> tuple[MeetingCreateOut, bool, int | None]:
    """Xử lý toàn bộ quy trình tải lên âm thanh và khởi tạo cuộc họp:

    1. Kiểm tra idempotency key để tránh tạo trùng bản ghi.
    2. Xác thực định dạng MIME và phần mở rộng tệp.
    3. Lưu tệp âm thanh vào Storage.
    4. Trích xuất metadata thời lượng qua ffprobe.
    5. Tạo bản ghi Meeting và Job trong cơ sở dữ liệu.
    6. Hoàn tất idempotency key và trả về kết quả tạo cuộc họp.
    """
    clean_ext = validate_extension_and_mime(file.filename or "", file.content_type)
    settings = get_settings()
    max_upload_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if file.size is not None and file.size > max_upload_bytes:
        raise _file_too_large()

    meeting_title = (
        title.strip()
        if title and title.strip()
        else ((file.filename or "Cuộc họp mới").strip()[:200] or "Cuộc họp mới")
    )

    # Đọc theo chunk để dấu nội dung không phụ thuộc kích thước file trong RAM.
    request_digest = hashlib.sha256()
    request_digest.update(
        json.dumps(
            {
                "title": meeting_title,
                "source": source,
                "num_speakers": num_speakers,
                "meeting_date": meeting_date,
                "consent_confirmed": True,
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    )
    file.file.seek(0)
    bytes_read = 0
    while chunk := file.file.read(UPLOAD_HASH_CHUNK_BYTES):
        bytes_read += len(chunk)
        if bytes_read > max_upload_bytes:
            raise _file_too_large()
        request_digest.update(chunk)
    file.file.seek(0)

    idempotency_service = IdempotencyService()
    idem_res = idempotency_service.check_or_start(
        session=db,
        user_id=user_id,
        key=idempotency_key,
        endpoint="/api/v1/meetings",
        request_hash=request_digest.hexdigest(),
    )

    if idem_res.is_replayed:
        return (
            MeetingCreateOut.model_validate(idem_res.response_body),
            True,
            idem_res.response_code,
        )

    db.commit()

    meeting_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())

    try:
        upload_result = storage.save_upload(
            meeting_id=meeting_id,
            extension=clean_ext,
            stream=file.file,
        )
        audio_file_path = storage.get_audio_path(meeting_id=meeting_id, extension=clean_ext)
    except FileTooLargeError as exc:
        _discard_upload(db, storage, meeting_id, user_id, idempotency_service, idem_res.record_id)
        raise _file_too_large() from exc
    except Exception:
        _discard_upload(db, storage, meeting_id, user_id, idempotency_service, idem_res.record_id)
        raise

    probe_fn = _get_probe_fn()
    try:
        probe_result = probe_fn(file_path=audio_file_path)
        duration_sec = probe_result.duration_sec
        if duration_sec is not None:
            if not math.isfinite(duration_sec) or duration_sec < 0:
                raise APIError(
                    code="AUDIO_INVALID",
                    message="Thời lượng tệp âm thanh không hợp lệ.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            if duration_sec > settings.MAX_DURATION_SEC:
                raise APIError(
                    code="AUDIO_TOO_LONG",
                    message="Thời lượng tệp âm thanh vượt quá giới hạn tối đa.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
    except APIError:
        _discard_upload(db, storage, meeting_id, user_id, idempotency_service, idem_res.record_id)
        raise
    except Exception as exc:
        _discard_upload(db, storage, meeting_id, user_id, idempotency_service, idem_res.record_id)
        raise APIError(
            code="AUDIO_INVALID",
            message="Tệp âm thanh bị lỗi hoặc định dạng không được hỗ trợ.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc

    try:
        now = datetime.now(UTC)
        retention_until = now + timedelta(days=settings.AUDIO_RETENTION_DAYS)
        meeting = Meeting(
            id=meeting_id,
            owner_id=user_id,
            title=meeting_title,
            source=source,
            status="queued",
            duration_sec=duration_sec,
            audio_path=upload_result.path,
            audio_sha256=upload_result.sha256,
            num_speakers_hint=num_speakers,
            meeting_date=meeting_date,
            consent_confirmed_at=now,
            retention_until=retention_until,
            version=1,
            created_at=now,
            updated_at=now,
        )
        job = Job(
            id=job_id,
            meeting_id=meeting_id,
            status="queued",
            stage="preprocess",
            progress=0.0,
            stage_status={
                "preprocess": "queued",
                "vad": "queued",
                "asr": "queued",
                "diarize": "queued",
                "merge": "queued",
                "summarize": "queued",
            },
            attempt=1,
            max_attempts=3,
            created_at=now,
        )
        db.add(meeting)
        db.add(job)

        response_data = {
            "meeting": {
                "id": meeting.id,
                "title": meeting.title,
                "source": meeting.source,
                "status": meeting.status,
                "language": "vi",
                "meeting_date": meeting.meeting_date,
                "duration_sec": meeting.duration_sec,
                "num_speakers_hint": meeting.num_speakers_hint,
                "audio": {
                    "available": True,
                    "mime_type": file.content_type or f"audio/{clean_ext}",
                    "size_bytes": upload_result.size_bytes,
                    "retention_until": (
                        meeting.retention_until.isoformat() if meeting.retention_until else None
                    ),
                },
                "artifacts": {
                    "transcript": "pending",
                    "diarization": "pending",
                    "summary": "pending",
                },
                "warnings": [],
                "latest_job_id": job.id,
                "created_at": meeting.created_at.isoformat(),
                "updated_at": meeting.updated_at.isoformat(),
                "version": meeting.version,
            },
            "job": {
                "id": job.id,
                "meeting_id": job.meeting_id,
                "status": job.status,
                "stage": job.stage,
                "from_stage": job.from_stage,
                "progress": job.progress,
                "stages": job.stage_status or {},
                "attempt": job.attempt,
                "max_attempts": job.max_attempts,
                "next_run_at": None,
                "error": None,
                "created_at": job.created_at.isoformat(),
                "started_at": None,
                "finished_at": None,
            },
        }

        if idem_res.record_id:
            idempotency_service.complete(
                session=db,
                record_id=idem_res.record_id,
                response_code=status.HTTP_201_CREATED,
                response_body=response_data,
            )
        db.commit()
    except Exception:
        db.rollback()
        _discard_upload(db, storage, meeting_id, user_id, idempotency_service, idem_res.record_id)
        raise

    logger.info(
        "Job %s đã được tạo cho cuộc họp %s",
        job_id,
        meeting_id,
        extra={
            "event": "job_created",
            "job_id": job_id,
            "meeting_id": meeting_id,
            "stage": "preprocess",
            "attempt": 1,
            "status": "queued",
        },
    )
    return MeetingCreateOut.model_validate(response_data), False, None
