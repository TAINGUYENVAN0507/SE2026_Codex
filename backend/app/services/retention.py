"""Dịch vụ thực thi chính sách lưu trữ (Retention Policy) cho audio và dữ liệu vận hành (BE-14).

Bao gồm:
- Dọn dẹp tệp âm thanh và artifacts của cuộc họp khi quá hạn retention_until.
- Đặt meeting.audio_path = None để audio.available trở thành false.
- Transcript và tóm tắt trong DB được giữ lại cho tới khi người dùng chủ động xóa.
- Bỏ qua các cuộc họp đang có tiến trình job active (queued, running, retry_scheduled).
- Xóa các bản ghi idempotency_keys quá hạn lưu trữ vận hành (OPERATIONAL_RETENTION_DAYS).
- Thử lại việc xóa tệp còn sót của lượt tải lên lỗi.
- Hỗ trợ cờ dry_run để kiểm tra mà không thay đổi dữ liệu hay ổ đĩa.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import Exists, delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.failed_upload import FailedUploadCleanup
from app.db.models.idempotency import IdempotencyKey
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.services.storage import Storage, StorageError

logger = logging.getLogger("backend.services.retention")
ACTIVE_JOB_STATUSES = ("queued", "running", "retry_scheduled")
CLEANUP_BATCH_SIZE = 100


def _has_active_job() -> Exists:
    return (
        select(Job.id)
        .where(
            Job.meeting_id == Meeting.id,
            Job.status.in_(ACTIVE_JOB_STATUSES),
        )
        .exists()
    )


def _expired_meeting_batches(db: Session, now: datetime) -> Iterator[list[Meeting]]:
    """Duyệt theo ID để meeting lỗi chỉ được xét một lần trong mỗi lượt quét."""
    candidates = (
        select(Meeting)
        .where(Meeting.retention_until < now, ~_has_active_job())
        .order_by(Meeting.id)
        .limit(CLEANUP_BATCH_SIZE)
    )
    last_id = None
    while True:
        statement = candidates if last_id is None else candidates.where(Meeting.id > last_id)
        batch = list(db.scalars(statement))
        if not batch:
            return
        last_id = batch[-1].id
        yield batch


def _lock_cleanup_batch(db: Session, batch: list[Meeting], now: datetime) -> list[Meeting]:
    """Dùng cùng khóa hàng với POST jobs và kiểm tra lại job trong snapshot mới."""
    meetings = list(
        db.scalars(
            select(Meeting)
            .where(Meeting.id.in_([meeting.id for meeting in batch]), Meeting.retention_until < now)
            .order_by(Meeting.id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    )
    if not meetings:
        return []
    active_ids = set(
        db.scalars(
            select(Job.meeting_id).where(
                Job.meeting_id.in_([meeting.id for meeting in meetings]),
                Job.status.in_(ACTIVE_JOB_STATUSES),
            )
        )
    )
    return [meeting for meeting in meetings if meeting.id not in active_ids]


def is_audio_retention_expired(
    retention_until: datetime | None,
    now: datetime | None = None,
) -> bool:
    """Kiểm tra tệp âm thanh đã quá hạn lưu trữ chưa theo đồng hồ UTC."""
    if retention_until is None:
        return False
    current_time = now if now is not None else datetime.now(UTC)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=UTC)
    target = (
        retention_until
        if retention_until.tzinfo is not None
        else retention_until.replace(tzinfo=UTC)
    )
    return current_time >= target


def _retry_failed_uploads(db: Session, storage: Storage, dry_run: bool) -> tuple[int, int]:
    """Đếm mục chờ hoặc dọn theo lô, bỏ qua mục đang được tiến trình khác xử lý."""
    if dry_run:
        return db.scalar(select(func.count()).select_from(FailedUploadCleanup)) or 0, 0

    cleaned, failures = 0, 0
    last_id = ""
    while True:
        batch = list(
            db.execute(
                select(FailedUploadCleanup, Meeting.id)
                .outerjoin(Meeting, Meeting.id == FailedUploadCleanup.meeting_id)
                .where(FailedUploadCleanup.meeting_id > last_id)
                .order_by(FailedUploadCleanup.meeting_id)
                .limit(CLEANUP_BATCH_SIZE)
                .with_for_update(of=FailedUploadCleanup, skip_locked=True)
            )
        )
        if not batch:
            return cleaned, failures

        for pending, committed_meeting_id in batch:
            last_id = pending.meeting_id
            if committed_meeting_id is not None:
                # Một lỗi kết nối lúc commit có thể che mất kết quả đã ghi thành công.
                db.delete(pending)
                continue
            try:
                storage.delete_meeting_files(pending.meeting_id)
            except StorageError:
                failures += 1
                logger.warning("Dọn lại upload chưa hoàn tất: meeting_id=%s", pending.meeting_id)
                continue
            db.delete(pending)
            cleaned += 1
        db.commit()


@dataclass
class CleanupResult:
    """Kết quả thống kê sau khi chạy tiến trình dọn dẹp dữ liệu hết hạn."""

    audio_expired_meetings: int
    operational_keys_cleaned: int
    dry_run: bool
    file_cleanup_failures: int = 0
    failed_uploads_cleaned: int = 0


def run_retention_cleanup(
    db: Session,
    storage: Storage,
    now: datetime | None = None,
    dry_run: bool = False,
) -> CleanupResult:
    """Quét và dọn dẹp các tệp audio/artifacts và idempotency_keys hết hạn.

    Args:
        db: Session cơ sở dữ liệu SQLAlchemy.
        storage: Dịch vụ lưu trữ tệp (Storage).
        now: Mốc thời gian UTC phục vụ kiểm thử (nếu None sẽ lấy datetime.now(timezone.utc)).
        dry_run: Nếu True, chỉ thống kê và log, không xóa tệp và không ghi DB.

    Returns:
        CleanupResult chứa số lượng tài nguyên đã xử lý.
    """
    settings = get_settings()
    current_time = now if now is not None else datetime.now(UTC)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=UTC)

    # Tìm cuộc họp đã hết hạn, kể cả bản chạy lại tóm tắt sau khi audio bị xóa.
    # Quy tắc biên: đúng lúc retention_until thì chưa xóa (retention_until < current_time)
    audio_cleaned_count = 0
    file_cleanup_failures = 0
    for batch in _expired_meeting_batches(db, current_time):
        if not dry_run:
            batch = _lock_cleanup_batch(db, batch, current_time)
        for meeting in batch:
            try:
                if meeting.audio_path is None and not storage.has_meeting_artifacts(meeting.id):
                    continue
                if not dry_run:
                    storage.delete_meeting_files(meeting.id)
            except StorageError:
                file_cleanup_failures += 1
                logger.warning("Dọn tệp hết hạn chưa hoàn tất: meeting_id=%s", meeting.id)
                continue
            if dry_run:
                logger.info("[dry-run] Sẽ xóa audio và artifacts của cuộc họp: %s", meeting.id)
            else:
                meeting.audio_path = None
                meeting.updated_at = current_time
                logger.info("Đã dọn dẹp audio và artifacts hết hạn của cuộc họp: %s", meeting.id)
            audio_cleaned_count += 1
        if not dry_run:
            db.commit()

    failed_uploads_cleaned, upload_cleanup_failures = _retry_failed_uploads(db, storage, dry_run)

    # Dọn dẹp dữ liệu vận hành (idempotency_keys).
    op_days = settings.OPERATIONAL_RETENTION_DAYS
    op_cutoff = current_time - timedelta(days=op_days)

    expired_key = IdempotencyKey.created_at < op_cutoff
    if dry_run:
        idempotency_cleaned_count = db.scalar(
            select(func.count()).select_from(IdempotencyKey).where(expired_key)
        )
        if idempotency_cleaned_count:
            logger.info(
                "[dry-run] Sẽ xóa %d idempotency_keys cũ hơn %d ngày (trước %s)",
                idempotency_cleaned_count,
                op_days,
                op_cutoff.isoformat(),
            )
    else:
        result = db.execute(
            delete(IdempotencyKey).where(expired_key).execution_options(synchronize_session=False)
        )
        idempotency_cleaned_count = result.rowcount
        db.commit()
        if idempotency_cleaned_count:
            logger.info(
                "Đã xóa %d idempotency_keys cũ hơn %d ngày",
                idempotency_cleaned_count,
                op_days,
            )

    return CleanupResult(
        audio_expired_meetings=audio_cleaned_count,
        operational_keys_cleaned=idempotency_cleaned_count,
        dry_run=dry_run,
        file_cleanup_failures=file_cleanup_failures + upload_cleanup_failures,
        failed_uploads_cleaned=failed_uploads_cleaned,
    )
