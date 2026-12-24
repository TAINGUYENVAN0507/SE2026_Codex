"""Kiểm thử tính idempotent của lệnh seed dữ liệu demo."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.action_item import ActionItem
from app.db.models.conversation import Message
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.scripts.seed import DEMO_MEETING_ID, DEMO_USER_EMAIL, run_seed
from app.services.conversations_service import list_conversation_messages, list_user_conversations
from app.services.meetings.access import require_meeting


def test_seed_missing_env_raises_error(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kiểm tra nếu thiếu biến môi trường SEED_DEMO_PASSWORD thì seed báo lỗi rõ ràng."""
    monkeypatch.delenv("SEED_DEMO_PASSWORD", raising=False)
    expected_err = "Thiếu biến môi trường SEED_DEMO_PASSWORD bắt buộc để seed tài khoản demo."
    with pytest.raises(ValueError, match=expected_err):
        run_seed(db_session)


def test_seed_is_idempotent(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kiểm tra chạy seed 2 lần: lần 1 tạo dữ liệu, lần 2 số row không đổi."""
    monkeypatch.setenv("SEED_DEMO_PASSWORD", "demo_secret_2026")
    # Lần 1: Chạy seed
    stats_first = run_seed(db_session)
    assert stats_first["users_created"] == 3
    assert stats_first["meetings_created"] == 1
    assert stats_first["speakers_created"] == 2
    assert stats_first["segments_created"] == 3
    assert stats_first["summaries_created"] == 1
    assert stats_first["action_items_created"] == 2

    # Đếm số lượng row hiện tại
    users_count_1 = len(db_session.execute(select(User)).scalars().all())
    meetings_count_1 = len(db_session.execute(select(Meeting)).scalars().all())
    speakers_count_1 = len(db_session.execute(select(Speaker)).scalars().all())
    segments_count_1 = len(db_session.execute(select(Segment)).scalars().all())
    summaries_count_1 = len(db_session.execute(select(Summary)).scalars().all())
    action_items_count_1 = len(db_session.execute(select(ActionItem)).scalars().all())

    assert users_count_1 == 3
    assert meetings_count_1 == 1
    assert speakers_count_1 == 2
    assert segments_count_1 == 3
    assert summaries_count_1 == 1
    assert action_items_count_1 == 2

    # Kiểm tra segment có 1 segment speaker_id = null theo yêu cầu đề bài
    null_speaker_segments = (
        db_session.execute(select(Segment).where(Segment.speaker_id.is_(None))).scalars().all()
    )
    assert len(null_speaker_segments) == 1

    # Lần 2: Chạy seed lại trên cùng DB
    stats_second = run_seed(db_session)
    assert stats_second["users_created"] == 0
    assert stats_second["meetings_created"] == 0
    assert stats_second["speakers_created"] == 0
    assert stats_second["segments_created"] == 0
    assert stats_second["summaries_created"] == 0
    assert stats_second["action_items_created"] == 0

    # Đếm lại số row: phải giữ nguyên không đổi
    users_count_2 = len(db_session.execute(select(User)).scalars().all())
    meetings_count_2 = len(db_session.execute(select(Meeting)).scalars().all())
    speakers_count_2 = len(db_session.execute(select(Speaker)).scalars().all())
    segments_count_2 = len(db_session.execute(select(Segment)).scalars().all())
    summaries_count_2 = len(db_session.execute(select(Summary)).scalars().all())
    action_items_count_2 = len(db_session.execute(select(ActionItem)).scalars().all())

    assert users_count_2 == users_count_1
    assert meetings_count_2 == meetings_count_1
    assert speakers_count_2 == speakers_count_1
    assert segments_count_2 == segments_count_1
    assert summaries_count_2 == summaries_count_1
    assert action_items_count_2 == action_items_count_1


def test_seed_shows_sharing_and_chat_between_accounts(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hai tài khoản kia xem được cuộc họp qua nhóm; chủ có sẵn tin chưa đọc (SH-06)."""
    monkeypatch.setenv("SEED_DEMO_PASSWORD", "demo_secret_2026")
    run_seed(db_session)

    users = {u.email: u.id for u in db_session.scalars(select(User))}
    others = [user_id for email, user_id in users.items() if email != DEMO_USER_EMAIL]
    assert len(others) == 2
    for user_id in others:
        _, access = require_meeting(db_session, DEMO_MEETING_ID, user_id, need="read")
        assert access == "viewer"

    conversations = list_user_conversations(db_session, users[DEMO_USER_EMAIL]).items
    assert sorted(c.kind for c in conversations) == ["direct", "group"]
    assert all(c.unread_count > 0 for c in conversations)
    in_group = next(c for c in conversations if c.kind == "group")
    messages = list_conversation_messages(db_session, in_group.id, others[0]).items
    assert [m.meeting.id for m in messages if m.meeting] == [DEMO_MEETING_ID]


def test_seed_again_adds_no_group_share_or_message(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chạy lại seed không sinh thêm nhóm, thành viên, lượt chia sẻ hay tin nhắn (SH-06)."""
    monkeypatch.setenv("SEED_DEMO_PASSWORD", "demo_secret_2026")
    tables = (User, Group, GroupMember, MeetingShare, Message)

    def count() -> list[int]:
        return [len(db_session.scalars(select(table)).all()) for table in tables]

    run_seed(db_session)
    first = count()
    second_stats = run_seed(db_session)

    assert first[1:4] == [1, 3, 1]
    assert count() == first
    assert set(second_stats.values()) == {0}
