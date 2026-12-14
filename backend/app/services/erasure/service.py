"""Dịch vụ xóa hoàn toàn cuộc họp khỏi mọi nơi lưu trữ (BE-18).

Bao gồm:
- Hủy các job đang active của cuộc họp.
- Xóa tệp âm thanh gốc và các tệp artifacts trên ổ đĩa.
- Xóa các bản ghi idempotency_keys của người dùng liên quan đến cuộc họp.
- Xóa cuộc họp và các bản ghi phụ thuộc khỏi cơ sở dữ liệu.
- Ghi log bảo mật: chỉ ghi ID, không ghi tiêu đề, tên tệp hay nội dung.
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import status
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.edit_event import EditEvent
from app.db.models.failed_upload import FailedUploadCleanup
from app.db.models.idempotency import IdempotencyKey
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.services.retention import ACTIVE_JOB_STATUSES, CLEANUP_BATCH_SIZE
from app.services.storage import Storage, StorageError

logger = logging.getLogger("backend.services.erasure")


def _contains_meeting_id(payload: Any, meeting_id: str) -> bool:
    """Kiểm tra xem dữ liệu JSON có chứa meeting_id hay không."""
    if not payload:
        return False
    if isinstance(payload, str):
        return meeting_id in payload
    try:
        serialized = json.dumps(payload)
        return meeting_id in serialized
    except (TypeError, ValueError):
        return meeting_id in str(payload)


def erase_meeting(
    db: Session,
    storage: Storage,
    meeting_id: str,
    current_user_id: str,
) -> None:
    """Xóa hoàn toàn cuộc họp khỏi toàn bộ các kho dữ liệu (DB, storage, idempotency).

    Raises:
        APIError: 404 MEETING_NOT_FOUND nếu cuộc họp không tồn tại hoặc không thuộc quyền sở hữu.
    """
    meeting = db.execute(select(Meeting).where(Meeting.id == meeting_id)).scalar_one_or_none()

    if not meeting or meeting.owner_id != current_user_id:
        raise APIError(
            code="MEETING_NOT_FOUND",
            message="Không tìm thấy cuộc họp được yêu cầu.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # 1. Chuyển trạng thái các job đang active sang cancelled
    active_jobs = (
        db.execute(
            select(Job).where(
                Job.meeting_id == meeting.id,
                Job.status.in_(["queued", "running", "retry_scheduled"]),
            )
        )
        .scalars()
        .all()
    )
    now_utc = datetime.now(UTC)
    for aj in active_jobs:
        aj.status = "cancelled"
        aj.updated_at = now_utc
    if active_jobs:
        db.commit()

    # 2. Xóa audio và artifacts trên đĩa
    try:
        storage.delete_meeting_files(meeting_id)
    except StorageError as exc:
        logger.warning("Xóa tệp chưa hoàn tất: meeting_id=%s", meeting_id)
        raise APIError(
            code="INTERNAL_ERROR",
            message="Chưa xóa hết tệp cuộc họp. Vui lòng thử lại.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc

    # 3. Xóa các dòng idempotency_keys của owner có response_body hoặc endpoint chứa meeting_id
    user_idem_records = (
        db.execute(select(IdempotencyKey).where(IdempotencyKey.user_id == current_user_id))
        .scalars()
        .all()
    )
    keys_to_delete: list[str] = []
    for rec in user_idem_records:
        has_endpoint_match = bool(rec.endpoint and meeting_id in rec.endpoint)
        has_body_match = bool(
            rec.response_body and _contains_meeting_id(rec.response_body, meeting_id)
        )
        if has_endpoint_match or has_body_match:
            keys_to_delete.append(rec.id)

    if keys_to_delete:
        db.execute(delete(IdempotencyKey).where(IdempotencyKey.id.in_(keys_to_delete)))

    # 4. Xóa cuộc họp và các bảng liên quan khỏi DB
    db.delete(meeting)
    db.flush()
    db.execute(delete(EditEvent).where(EditEvent.meeting_id == meeting_id))
    db.commit()

    # 5. Ghi log bảo mật: chỉ ghi ID, không ghi tiêu đề, tên file, nội dung (PRIV-12, PRIV-10)
    logger.info("Đã xóa cuộc họp: meeting_id=%s", meeting_id)


def _erase_postgres_batch(
    db: Session, storage: Storage, user_id: str, meeting_ids: list[str]
) -> None:
    """Dùng FK cascade của PostgreSQL và chỉ xóa dữ liệu khi đã dọn được tệp."""
    db.execute(
        update(Job)
        .where(Job.meeting_id.in_(meeting_ids), Job.status.in_(ACTIVE_JOB_STATUSES))
        .values(status="cancelled", updated_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    db.commit()

    removed = []
    failure = None
    for mid in meeting_ids:
        try:
            storage.delete_meeting_files(mid)
        except StorageError as exc:
            failure = exc
            logger.warning("Xóa tệp chưa hoàn tất: meeting_id=%s", mid)
            break
        removed.append(mid)

    if removed:
        # Khóa các hàng cha trước khi dọn key để không có retry mới chen vào.
        db.execute(
            select(Meeting.id)
            .where(Meeting.owner_id == user_id, Meeting.id.in_(removed))
            .order_by(Meeting.id)
            .with_for_update()
        ).all()
        body = IdempotencyKey.response_body
        db.execute(
            delete(IdempotencyKey)
            .where(
                IdempotencyKey.user_id == user_id,
                or_(
                    body["meeting"]["id"].as_string().in_(removed),
                    body["meeting_id"].as_string().in_(removed),
                    body["id"].as_string().in_(removed),
                    IdempotencyKey.endpoint.in_(
                        [f"/api/v1/meetings/{mid}/jobs" for mid in removed]
                    ),
                ),
            )
            .execution_options(synchronize_session=False)
        )
        db.execute(delete(Meeting).where(Meeting.owner_id == user_id, Meeting.id.in_(removed)))
        db.commit()
    if failure:
        raise APIError(
            code="INTERNAL_ERROR",
            message="Chưa xóa hết tệp cuộc họp. Vui lòng thử lại.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from failure


def erase_user(
    db: Session,
    storage: Storage,
    user_id: str,
) -> None:
    """Xóa hoàn toàn tài khoản người dùng và toàn bộ dữ liệu thuộc sở hữu (BE-18).

    Bao gồm:
    - Xóa toàn bộ cuộc họp thuộc sở hữu của người dùng (audio, artifacts, jobs, segments, summary).
    - Xóa các bản ghi idempotency_keys của người dùng.
    - Xóa bản ghi người dùng khỏi cơ sở dữ liệu.
    - Ghi log bảo mật: chỉ ghi ID (PRIV-10).
    """
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        return

    owned = (
        select(Meeting.id)
        .where(Meeting.owner_id == user_id)
        .order_by(Meeting.id)
        .limit(CLEANUP_BATCH_SIZE)
    )
    while True:
        meeting_ids = list(db.scalars(owned))
        if meeting_ids:
            if db.get_bind().dialect.name == "postgresql":
                _erase_postgres_batch(db, storage, user_id, meeting_ids)
            else:
                for meeting_id in meeting_ids:
                    erase_meeting(db, storage, meeting_id, user_id)
            continue

        # Mỗi lần xóa có thể đã nhả khóa. Chỉ kết thúc khi không còn cuộc họp
        # dưới khóa chặn FK của upload mới, giữ khóa đến lúc xóa tài khoản.
        user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is None:
            return
        if db.scalar(owned) is None:
            break
        db.rollback()
    pending_uploads = db.scalars(
        select(FailedUploadCleanup)
        .where(FailedUploadCleanup.owner_id == user_id)
        .order_by(FailedUploadCleanup.meeting_id)
        .with_for_update()
    )
    for pending in pending_uploads:
        meeting_id = pending.meeting_id
        try:
            storage.delete_meeting_files(meeting_id)
        except StorageError as exc:
            db.rollback()
            logger.warning("Xóa tệp upload chưa hoàn tất: meeting_id=%s", meeting_id)
            raise APIError(
                code="INTERNAL_ERROR",
                message="Chưa xóa hết tệp đã tải lên. Vui lòng thử lại.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ) from exc
        db.delete(pending)

    # 2. Xóa toàn bộ idempotency_keys của người dùng
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.user_id == user_id))

    # 3. Xóa người dùng
    db.delete(user)
    db.commit()

    # 4. Ghi log bảo mật: chỉ ghi user_id
    logger.info("Đã xóa tài khoản người dùng: user_id=%s", user_id)
