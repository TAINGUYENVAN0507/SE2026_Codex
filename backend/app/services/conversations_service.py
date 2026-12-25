"""Dịch vụ nghiệp vụ cho hội thoại, tin nhắn, thẻ cuộc họp và giới hạn tốc độ gửi (BE-21)."""

import logging
import math
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.conversation import Conversation, ConversationRead, Message
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.schemas.auth import UserOut
from app.schemas.conversation import (
    ConversationListOut,
    ConversationOut,
    MeetingCardOut,
    MessageListOut,
    MessageOut,
    MessageSenderOut,
)
from app.services.meetings.access import readable_by, require_meeting
from app.services.shares_service import ensure_share_in_tx

logger = logging.getLogger("backend.services.conversations")

# Giá trị khởi tạo theo thiết kế 2026-12-23; hiệu chỉnh sau khi đo thực tế (BE-21).
MESSAGE_RATE_LIMIT_MAX = 20
MESSAGE_RATE_LIMIT_WINDOW_SECONDS = 60
CONVERSATION_LIST_LIMIT = 100

_UNAVAILABLE_CARD = MeetingCardOut(
    available=False,
    id=None,
    title=None,
    meeting_date=None,
    status=None,
)


def utc_now() -> datetime:
    """Trả về thời điểm hiện tại UTC (tách hàm để test dùng đồng hồ giả)."""
    return datetime.now(UTC)


def _conversation_not_found() -> APIError:
    return APIError(
        code="CONVERSATION_NOT_FOUND",
        message="Không tìm thấy hội thoại được yêu cầu.",
        status_code=status.HTTP_404_NOT_FOUND,
    )


def _is_participant(db: Session, conv: Conversation, user_id: str) -> bool:
    if conv.group_id is None:
        return user_id in (conv.user_a_id, conv.user_b_id)
    return (
        db.scalar(
            select(GroupMember.user_id).where(
                GroupMember.group_id == conv.group_id,
                GroupMember.user_id == user_id,
            )
        )
        is not None
    )


def _lock_card_receiver_before_conversation(
    db: Session,
    conversation_id: str,
    current_user_id: str,
) -> None:
    """Khóa hàng bên nhận (groups/users) trước conversations khi gửi thẻ cuộc họp.

    Thứ tự khóa `groups` (FOR UPDATE) -> `conversations` (FOR UPDATE) đồng bộ với
    các API quản lý nhóm; `users` (FOR NO KEY UPDATE) -> `conversations` (FOR UPDATE)
    đồng bộ với `erase_user`, tránh deadlock và ngăn thành viên vừa rời nhóm để lại
    lượt chia sẻ.
    """
    row = db.execute(
        select(Conversation.group_id, Conversation.user_a_id, Conversation.user_b_id).where(
            Conversation.id == conversation_id
        )
    ).one_or_none()
    if row is None:
        raise _conversation_not_found()

    group_id, user_a_id, user_b_id = row
    if group_id is not None:
        group = db.execute(
            select(Group.id).where(Group.id == group_id).with_for_update()
        ).scalar_one_or_none()
        if group is None:
            db.rollback()
            raise _conversation_not_found()
        return

    if current_user_id not in (user_a_id, user_b_id):
        raise _conversation_not_found()
    other_id = user_b_id if user_a_id == current_user_id else user_a_id
    assert other_id is not None
    other_stmt = select(User.id).where(User.id == other_id)
    if db.get_bind().dialect.name == "postgresql":
        other_stmt = other_stmt.with_for_update(key_share=True)
    else:
        other_stmt = other_stmt.with_for_update()
    other = db.execute(other_stmt).scalar_one_or_none()
    if other is None:
        db.rollback()
        raise _conversation_not_found()


def _require_conversation(
    db: Session,
    conversation_id: str,
    user_id: str,
    *,
    lock: bool = False,
) -> Conversation:
    stmt = select(Conversation).where(Conversation.id == conversation_id)
    if lock:
        stmt = stmt.with_for_update()
    conv = db.execute(stmt).scalar_one_or_none()
    if conv is None or not _is_participant(db, conv, user_id):
        if lock:
            db.rollback()
        raise _conversation_not_found()
    return conv


def _load_readable_meetings(
    db: Session,
    meeting_ids: set[str],
    user_id: str,
) -> dict[str, Meeting]:
    """Tải hàng loạt mọi cuộc họp mà người dùng hiện còn quyền đọc trong 1 truy vấn."""
    if not meeting_ids:
        return {}
    rows = db.scalars(
        select(Meeting).where(Meeting.id.in_(meeting_ids), readable_by(user_id))
    ).all()
    return {meeting.id: meeting for meeting in rows}


def _to_message_out(
    msg: Message,
    sender: User,
    readable_meetings: dict[str, Meeting],
) -> MessageOut:
    card: MeetingCardOut | None = None
    if msg.kind == "meeting":
        meeting = readable_meetings.get(msg.meeting_id) if msg.meeting_id else None
        if meeting is not None:
            card = MeetingCardOut(
                available=True,
                id=meeting.id,
                title=meeting.title,
                meeting_date=meeting.meeting_date,
                status=meeting.status,  # type: ignore[arg-type]
            )
        else:
            card = _UNAVAILABLE_CARD
    return MessageOut(
        id=msg.id,
        seq=msg.seq,
        kind=msg.kind,  # type: ignore[arg-type]
        sender=MessageSenderOut(id=sender.id, display_name=sender.display_name),
        body=msg.body,
        meeting=card,
        created_at=msg.created_at,
    )


def _upsert_read_seq_in_tx(
    db: Session,
    conversation_id: str,
    user_id: str,
    seq: int,
) -> None:
    """Cập nhật mốc đã đọc trong cùng giao dịch, chỉ tăng không lùi."""
    if db.get_bind().dialect.name == "postgresql":
        stmt = pg_insert(ConversationRead).values(
            conversation_id=conversation_id,
            user_id=user_id,
            last_read_seq=seq,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[ConversationRead.conversation_id, ConversationRead.user_id],
            set_={
                "last_read_seq": func.greatest(
                    ConversationRead.last_read_seq, stmt.excluded.last_read_seq
                )
            },
        )
        db.execute(stmt)
        return

    existing = db.execute(
        select(ConversationRead).where(
            ConversationRead.conversation_id == conversation_id,
            ConversationRead.user_id == user_id,
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            ConversationRead(
                conversation_id=conversation_id,
                user_id=user_id,
                last_read_seq=seq,
            )
        )
    elif seq > existing.last_read_seq:
        existing.last_read_seq = seq


def _build_conversation_out_batch(
    db: Session,
    conversations: list[Conversation],
    current_user_id: str,
) -> list[ConversationOut]:
    """Dựng danh sách ConversationOut theo lô (O(1) truy vấn, không N+1)."""
    if not conversations:
        return []

    conv_ids = [c.id for c in conversations]
    group_ids = {c.group_id for c in conversations if c.group_id is not None}
    other_user_ids = {
        (c.user_b_id if c.user_a_id == current_user_id else c.user_a_id)
        for c in conversations
        if c.group_id is None
    }
    other_user_ids.discard(None)

    groups_by_id: dict[str, Group] = {}
    if group_ids:
        groups_by_id = {
            g.id: g for g in db.scalars(select(Group).where(Group.id.in_(group_ids))).all()
        }

    # Tin cuối cùng còn tồn tại trong mỗi hội thoại
    ranked_msgs = (
        select(
            Message.id.label("msg_id"),
            func.row_number()
            .over(partition_by=Message.conversation_id, order_by=Message.seq.desc())
            .label("rn"),
        )
        .where(Message.conversation_id.in_(conv_ids))
        .subquery()
    )
    last_messages = db.scalars(
        select(Message)
        .join(ranked_msgs, Message.id == ranked_msgs.c.msg_id)
        .where(ranked_msgs.c.rn == 1)
    ).all()
    last_msg_by_conv = {m.conversation_id: m for m in last_messages}

    # Số tin chưa đọc thực tế (đếm tin có seq > last_read_seq)
    unread_rows = db.execute(
        select(Message.conversation_id, func.count(Message.id))
        .outerjoin(
            ConversationRead,
            and_(
                ConversationRead.conversation_id == Message.conversation_id,
                ConversationRead.user_id == current_user_id,
            ),
        )
        .where(
            Message.conversation_id.in_(conv_ids),
            Message.seq > func.coalesce(ConversationRead.last_read_seq, 0),
        )
        .group_by(Message.conversation_id)
    ).all()
    unread_by_conv = {cid: int(cnt) for cid, cnt in unread_rows}

    user_ids_to_load = set(other_user_ids) | {m.sender_id for m in last_messages}
    users_by_id: dict[str, User] = {}
    if user_ids_to_load:
        users_by_id = {
            u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids_to_load))).all()
        }

    meeting_ids = {
        m.meeting_id for m in last_messages if m.kind == "meeting" and m.meeting_id is not None
    }
    readable_meetings = _load_readable_meetings(db, meeting_ids, current_user_id)

    items: list[ConversationOut] = []
    for conv in conversations:
        last_msg = last_msg_by_conv.get(conv.id)
        last_msg_out: MessageOut | None = None
        if last_msg is not None and last_msg.sender_id in users_by_id:
            last_msg_out = _to_message_out(
                last_msg, users_by_id[last_msg.sender_id], readable_meetings
            )

        if conv.group_id is not None:
            grp = groups_by_id.get(conv.group_id)
            if grp is None:
                continue
            items.append(
                ConversationOut(
                    id=conv.id,
                    kind="group",
                    title=grp.name,
                    group_id=grp.id,
                    other_user=None,
                    last_message=last_msg_out,
                    last_message_at=last_msg.created_at if last_msg else conv.last_message_at,
                    unread_count=unread_by_conv.get(conv.id, 0),
                )
            )
        else:
            other_id = conv.user_b_id if conv.user_a_id == current_user_id else conv.user_a_id
            other = users_by_id.get(other_id) if other_id else None
            if other is None:
                continue
            items.append(
                ConversationOut(
                    id=conv.id,
                    kind="direct",
                    title=other.display_name,
                    group_id=None,
                    other_user=UserOut(
                        id=other.id, email=other.email, display_name=other.display_name
                    ),
                    last_message=last_msg_out,
                    last_message_at=last_msg.created_at if last_msg else conv.last_message_at,
                    unread_count=unread_by_conv.get(conv.id, 0),
                )
            )
    return items


def list_user_conversations(db: Session, current_user_id: str) -> ConversationListOut:
    """Liệt kê tối đa 100 hội thoại của người dùng, mới nhất đứng trước."""
    in_group = exists(
        select(1).where(
            GroupMember.group_id == Conversation.group_id,
            GroupMember.user_id == current_user_id,
        )
    )
    conversations = list(
        db.scalars(
            select(Conversation)
            .where(
                or_(
                    Conversation.user_a_id == current_user_id,
                    Conversation.user_b_id == current_user_id,
                    in_group,
                )
            )
            .order_by(
                func.coalesce(Conversation.last_message_at, Conversation.created_at).desc(),
                Conversation.id.desc(),
            )
            .limit(CONVERSATION_LIST_LIMIT)
        ).all()
    )
    return ConversationListOut(
        items=_build_conversation_out_batch(db, conversations, current_user_id)
    )


def open_direct_conversation(
    db: Session,
    current_user_id: str,
    email: str,
) -> tuple[ConversationOut, bool]:
    """Mở hội thoại hai người theo email. Trả về (ConversationOut, created)."""
    target = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if target is None:
        raise APIError(
            code="USER_NOT_FOUND",
            message="Không tìm thấy tài khoản với email này.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if target.id == current_user_id:
        raise APIError(
            code="CANNOT_TARGET_SELF",
            message="Không thể mở hội thoại với chính mình.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    user_a_id, user_b_id = (
        (current_user_id, target.id)
        if current_user_id < target.id
        else (target.id, current_user_id)
    )
    created = False

    if db.get_bind().dialect.name == "postgresql":
        inserted_id = db.scalar(
            pg_insert(Conversation)
            .values(
                id=str(uuid.uuid4()),
                group_id=None,
                user_a_id=user_a_id,
                user_b_id=user_b_id,
                last_seq=0,
                created_at=utc_now(),
            )
            .on_conflict_do_nothing(constraint="uq_conversations_direct_pair")
            .returning(Conversation.id)
        )
        if inserted_id is not None:
            conv = db.get(Conversation, inserted_id)
            assert conv is not None
            created = True
        else:
            conv = db.execute(
                select(Conversation).where(
                    Conversation.user_a_id == user_a_id,
                    Conversation.user_b_id == user_b_id,
                )
            ).scalar_one()
        db.commit()
    else:
        conv = db.execute(
            select(Conversation).where(
                Conversation.user_a_id == user_a_id,
                Conversation.user_b_id == user_b_id,
            )
        ).scalar_one_or_none()
        if conv is None:
            conv = Conversation(
                id=str(uuid.uuid4()),
                group_id=None,
                user_a_id=user_a_id,
                user_b_id=user_b_id,
                last_seq=0,
                created_at=utc_now(),
            )
            try:
                with db.begin_nested():
                    db.add(conv)
                    db.flush()
                created = True
            except IntegrityError:
                conv = db.execute(
                    select(Conversation).where(
                        Conversation.user_a_id == user_a_id,
                        Conversation.user_b_id == user_b_id,
                    )
                ).scalar_one()
            db.commit()

    if created:
        logger.info(
            "Đã mở hội thoại trực tiếp: conversation_id=%s actor_id=%s",
            conv.id,
            current_user_id,
        )
    out = _build_conversation_out_batch(db, [conv], current_user_id)[0]
    return out, created


def list_conversation_messages(
    db: Session,
    conversation_id: str,
    current_user_id: str,
    *,
    after: int | None = None,
    before: int | None = None,
    limit: int = 50,
) -> MessageListOut:
    """Đọc tin nhắn theo seq tăng dần với số truy vấn cố định O(1)."""
    if after is not None and before is not None:
        raise APIError(
            code="VALIDATION_ERROR",
            message="Không thể gửi đồng thời cả tham số after và before.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    conv = _require_conversation(db, conversation_id, current_user_id)

    if after is not None and after > conv.last_seq:
        return MessageListOut(items=[])

    stmt = (
        select(Message, User)
        .join(User, User.id == Message.sender_id)
        .where(Message.conversation_id == conv.id)
    )
    if after is not None:
        effective_after = min(after, conv.last_seq)
        rows = list(
            db.execute(
                stmt.where(Message.seq > effective_after).order_by(Message.seq.asc()).limit(limit)
            ).all()
        )
    elif before is not None:
        effective_before = min(before, conv.last_seq + 1)
        rows = list(
            reversed(
                db.execute(
                    stmt.where(Message.seq < effective_before)
                    .order_by(Message.seq.desc())
                    .limit(limit)
                ).all()
            )
        )
    else:
        rows = list(reversed(db.execute(stmt.order_by(Message.seq.desc()).limit(limit)).all()))

    meeting_ids = {
        msg.meeting_id for msg, _ in rows if msg.kind == "meeting" and msg.meeting_id is not None
    }
    readable_meetings = _load_readable_meetings(db, meeting_ids, current_user_id)

    items = [_to_message_out(msg, sender, readable_meetings) for msg, sender in rows]
    return MessageListOut(items=items)


def _enforce_rate_limit(db: Session, sender_id: str, now: datetime) -> None:
    """Đếm số tin nhắn của tài khoản trong 60 giây gần nhất tại DB; quá 20 trả 429."""
    cutoff = now - timedelta(seconds=MESSAGE_RATE_LIMIT_WINDOW_SECONDS)
    recent_times = list(
        db.scalars(
            select(Message.created_at)
            .where(
                Message.sender_id == sender_id,
                Message.created_at > cutoff,
            )
            .order_by(Message.created_at.asc())
        ).all()
    )
    if len(recent_times) < MESSAGE_RATE_LIMIT_MAX:
        return

    oldest = recent_times[len(recent_times) - MESSAGE_RATE_LIMIT_MAX]
    if oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=UTC)
    unlock_at = oldest + timedelta(seconds=MESSAGE_RATE_LIMIT_WINDOW_SECONDS)
    retry_after = max(1, math.ceil((unlock_at - now).total_seconds()))
    db.rollback()
    raise APIError(
        code="RATE_LIMITED",
        message=f"Bạn gửi tin quá nhanh. Vui lòng thử lại sau {retry_after} giây.",
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={"Retry-After": str(retry_after)},
    )


def send_conversation_message(
    db: Session,
    conversation_id: str,
    current_user_id: str,
    *,
    client_message_id: str,
    body: str | None = None,
    meeting_id: str | None = None,
) -> tuple[MessageOut, bool]:
    """Gửi tin chữ hoặc thẻ cuộc họp trong một giao dịch khóa hàng conversations.

    Trả về (MessageOut, created): created=False (200) nếu client_message_id đã tồn tại.
    """
    if meeting_id is not None:
        _lock_card_receiver_before_conversation(db, conversation_id, current_user_id)

    conv = _require_conversation(db, conversation_id, current_user_id, lock=True)

    # 1. Chống gửi trùng theo client_message_id trước khi tính rate limit.
    existing = db.execute(
        select(Message, User)
        .join(User, User.id == Message.sender_id)
        .where(
            Message.conversation_id == conv.id,
            Message.sender_id == current_user_id,
            Message.client_message_id == client_message_id,
        )
    ).one_or_none()
    if existing is not None:
        msg, sender = existing
        readable_meetings = _load_readable_meetings(
            db,
            {msg.meeting_id} if msg.kind == "meeting" and msg.meeting_id else set(),
            current_user_id,
        )
        db.commit()
        return _to_message_out(msg, sender, readable_meetings), False

    # 2. Giới hạn tốc độ gửi theo cơ sở dữ liệu (an toàn khi API chạy nhiều process).
    now = utc_now()
    _enforce_rate_limit(db, current_user_id, now)

    # 3. Nếu là thẻ cuộc họp: kiểm quyền chủ và tạo lượt chia sẻ trong cùng giao dịch.
    target_meeting: Meeting | None = None
    if meeting_id is not None:
        try:
            target_meeting, _ = require_meeting(db, meeting_id, current_user_id, need="write")
            if conv.group_id is not None:
                ensure_share_in_tx(db, meeting_id=target_meeting.id, group_id=conv.group_id)
            else:
                other_id = conv.user_b_id if conv.user_a_id == current_user_id else conv.user_a_id
                assert other_id is not None
                ensure_share_in_tx(db, meeting_id=target_meeting.id, user_id=other_id)
        except Exception:
            db.rollback()
            raise

    # 4. Cấp seq tăng liên tục dưới khóa hàng conversations, ghi tin và cập nhật mốc đọc.
    next_seq = conv.last_seq + 1
    conv.last_seq = next_seq
    conv.last_message_at = now

    msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conv.id,
        seq=next_seq,
        sender_id=current_user_id,
        kind="meeting" if target_meeting is not None else "text",
        body=None if target_meeting is not None else body,
        meeting_id=target_meeting.id if target_meeting is not None else None,
        client_message_id=client_message_id,
        created_at=now,
    )
    db.add(msg)
    db.flush()
    _upsert_read_seq_in_tx(db, conv.id, current_user_id, next_seq)

    sender = db.get(User, current_user_id)
    assert sender is not None
    readable_meetings = {target_meeting.id: target_meeting} if target_meeting is not None else {}

    db.commit()
    db.refresh(msg)
    logger.info(
        "Đã gửi tin nhắn: conversation_id=%s message_id=%s seq=%s kind=%s sender_id=%s",
        conv.id,
        msg.id,
        msg.seq,
        msg.kind,
        current_user_id,
    )
    return _to_message_out(msg, sender, readable_meetings), True


def mark_conversation_read(
    db: Session,
    conversation_id: str,
    current_user_id: str,
    seq: int,
) -> None:
    """Đánh dấu đã đọc tới mốc seq (chỉ tăng, không lùi và không vượt quá last_seq)."""
    conv = _require_conversation(db, conversation_id, current_user_id)
    clamped_seq = min(seq, conv.last_seq)
    _upsert_read_seq_in_tx(db, conv.id, current_user_id, clamped_seq)
    db.commit()
    logger.info(
        "Đã cập nhật mốc đọc: conversation_id=%s user_id=%s seq=%s",
        conv.id,
        current_user_id,
        clamped_seq,
    )
