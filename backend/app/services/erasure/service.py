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
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.conversation import Conversation, ConversationRead, Message
from app.db.models.edit_event import EditEvent
from app.db.models.failed_upload import FailedUploadCleanup
from app.db.models.group import Group, GroupMember
from app.db.models.idempotency import IdempotencyKey
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.user import User
from app.services.meetings.access import require_meeting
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
        APIError: 404 MEETING_NOT_FOUND nếu cuộc họp không tồn tại hoặc người gọi không phải chủ;
            403 FORBIDDEN nếu người gọi là người xem.
    """
    meeting, _ = require_meeting(db, meeting_id, current_user_id, need="write")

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
    if db.get_bind().dialect.name != "postgresql":
        db.execute(update(Message).where(Message.meeting_id == meeting_id).values(meeting_id=None))
        db.execute(delete(MeetingShare).where(MeetingShare.meeting_id == meeting_id))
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

    # 2. Chuyển chủ nhóm hoặc xóa nhóm rỗng trong giao dịch cuối sau khi đã khóa users
    owned_groups = list(
        db.scalars(
            select(Group)
            .where(Group.owner_id == user_id)
            .order_by(Group.id.asc())
            .with_for_update()
        )
    )
    if owned_groups:
        owned_group_ids = [group.id for group in owned_groups]
        ranked_members = (
            select(
                GroupMember.group_id,
                GroupMember.user_id,
                func.row_number()
                .over(
                    partition_by=GroupMember.group_id,
                    order_by=(GroupMember.joined_at.asc(), GroupMember.user_id.asc()),
                )
                .label("rn"),
            )
            .where(
                GroupMember.group_id.in_(owned_group_ids),
                GroupMember.user_id != user_id,
            )
            .subquery()
        )
        successors = dict(
            db.execute(
                select(ranked_members.c.group_id, ranked_members.c.user_id).where(
                    ranked_members.c.rn == 1
                )
            ).all()
        )
        empty_group_ids: list[str] = []
        for group in owned_groups:
            new_owner_id = successors.get(group.id)
            if new_owner_id is not None:
                group.owner_id = new_owner_id
            else:
                empty_group_ids.append(group.id)
        if empty_group_ids:
            if db.get_bind().dialect.name != "postgresql":
                empty_conv_ids = list(
                    db.scalars(
                        select(Conversation.id).where(Conversation.group_id.in_(empty_group_ids))
                    ).all()
                )
                if empty_conv_ids:
                    db.execute(
                        delete(ConversationRead).where(
                            ConversationRead.conversation_id.in_(empty_conv_ids)
                        )
                    )
                    db.execute(delete(Message).where(Message.conversation_id.in_(empty_conv_ids)))
                    db.execute(delete(Conversation).where(Conversation.id.in_(empty_conv_ids)))
                db.execute(delete(MeetingShare).where(MeetingShare.group_id.in_(empty_group_ids)))
                db.execute(delete(GroupMember).where(GroupMember.group_id.in_(empty_group_ids)))
            db.execute(delete(Group).where(Group.id.in_(empty_group_ids)))
        # Flush trước khi xóa users để ON DELETE CASCADE không xóa nhóm đã chuyển chủ.
        db.flush()

    if db.get_bind().dialect.name != "postgresql":
        direct_conv_ids = list(
            db.scalars(
                select(Conversation.id).where(
                    or_(Conversation.user_a_id == user_id, Conversation.user_b_id == user_id)
                )
            ).all()
        )
        if direct_conv_ids:
            db.execute(
                delete(ConversationRead).where(
                    ConversationRead.conversation_id.in_(direct_conv_ids)
                )
            )
            db.execute(delete(Message).where(Message.conversation_id.in_(direct_conv_ids)))
            db.execute(delete(Conversation).where(Conversation.id.in_(direct_conv_ids)))
        db.execute(delete(ConversationRead).where(ConversationRead.user_id == user_id))
        db.execute(delete(Message).where(Message.sender_id == user_id))
        db.execute(delete(GroupMember).where(GroupMember.user_id == user_id))
        db.execute(delete(MeetingShare).where(MeetingShare.user_id == user_id))

    # 3. Xóa toàn bộ idempotency_keys của người dùng
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.user_id == user_id))

    # 4. Xóa người dùng
    db.delete(user)
    db.commit()

    # 5. Ghi log bảo mật: chỉ ghi user_id
    logger.info("Đã xóa tài khoản người dùng: user_id=%s", user_id)
