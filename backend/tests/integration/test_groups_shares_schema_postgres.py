"""Kiểm thử schema, ràng buộc và migration 0011 trên PostgreSQL thật (BE-20)."""

import uuid

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.user import User
from tests.conftest import get_alembic_config


def _create_user(db: Session, prefix: str) -> User:
    user = User(
        id=str(uuid.uuid4()),
        email=f"{prefix}-{uuid.uuid4().hex[:8]}@example.com",
        display_name=prefix,
        password_hash="x",
    )
    db.add(user)
    db.flush()
    return user


def _create_meeting(db: Session, owner_id: str) -> Meeting:
    meeting = Meeting(
        id=str(uuid.uuid4()),
        owner_id=owner_id,
        title="Cuộc họp kiểm tra ràng buộc",
        source="upload",
        status="ready",
    )
    db.add(meeting)
    db.flush()
    return meeting


def _create_group(db: Session, owner_id: str, name: str = "Nhóm thử") -> Group:
    group = Group(id=str(uuid.uuid4()), name=name, owner_id=owner_id)
    db.add(group)
    db.flush()
    db.add(GroupMember(group_id=group.id, user_id=owner_id))
    db.flush()
    return group


def test_meeting_shares_check_and_unique_constraints_postgres(db_session: Session) -> None:
    """PostgreSQL chặn lượt chia sẻ có cả nhóm lẫn người, thiếu cả hai, hoặc trùng."""
    owner = _create_user(db_session, "owner")
    viewer_a = _create_user(db_session, "viewer-a")
    viewer_b = _create_user(db_session, "viewer-b")
    meeting = _create_meeting(db_session, owner.id)
    group_a = _create_group(db_session, owner.id, "Nhóm A")
    group_b = _create_group(db_session, owner.id, "Nhóm B")
    db_session.commit()

    # 1. Cả group_id lẫn user_id đều khác NULL -> bị CHECK chặn
    db_session.add(MeetingShare(meeting_id=meeting.id, group_id=group_a.id, user_id=viewer_a.id))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # 2. Cả group_id lẫn user_id đều NULL -> bị CHECK chặn
    db_session.add(MeetingShare(meeting_id=meeting.id, group_id=None, user_id=None))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # 3. Chia sẻ hợp lệ cho 2 nhóm khác nhau và 2 người khác nhau đều được phép
    db_session.add_all(
        [
            MeetingShare(meeting_id=meeting.id, group_id=group_a.id, user_id=None),
            MeetingShare(meeting_id=meeting.id, group_id=group_b.id, user_id=None),
            MeetingShare(meeting_id=meeting.id, group_id=None, user_id=viewer_a.id),
            MeetingShare(meeting_id=meeting.id, group_id=None, user_id=viewer_b.id),
        ]
    )
    db_session.commit()

    # 4. Chia sẻ trùng (meeting_id, group_id) -> bị UNIQUE chặn
    db_session.add(MeetingShare(meeting_id=meeting.id, group_id=group_a.id, user_id=None))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # 5. Chia sẻ trùng (meeting_id, user_id) -> bị UNIQUE chặn
    db_session.add(MeetingShare(meeting_id=meeting.id, group_id=None, user_id=viewer_a.id))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # 6. Xóa nhóm kéo theo xóa lượt chia sẻ của nhóm và thành viên nhóm (CASCADE)
    group_a_id = group_a.id
    group_b_id = group_b.id
    meeting_id = meeting.id
    db_session.execute(text("DELETE FROM groups WHERE id = :gid"), {"gid": group_a_id})
    db_session.commit()
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.group_id == group_a_id)) is None
    )
    assert db_session.scalar(select(GroupMember).where(GroupMember.group_id == group_a_id)) is None
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.group_id == group_b_id))
        is not None
    )

    # 7. Xóa cuộc họp kéo theo xóa mọi lượt chia sẻ còn lại của cuộc họp (CASCADE)
    db_session.execute(text("DELETE FROM meetings WHERE id = :mid"), {"mid": meeting_id})
    db_session.commit()
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.meeting_id == meeting_id)) is None
    )


def test_migration_0011_upgrade_and_downgrade_with_existing_data(require_postgres: str) -> None:
    """Nâng cấp lên 0011 rồi hạ cấp về 0010 khi database đã có dữ liệu không gây lỗi."""
    cfg = get_alembic_config(require_postgres)
    engine = create_engine(require_postgres)
    try:
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "0010_job_claim_id")

        owner_id = str(uuid.uuid4())
        viewer_id = str(uuid.uuid4())
        meeting_id = str(uuid.uuid4())
        with Session(engine) as session:
            session.add_all(
                [
                    User(
                        id=owner_id,
                        email=f"mig-owner-{uuid.uuid4().hex[:8]}@example.com",
                        display_name="Chủ họp",
                        password_hash="x",
                    ),
                    User(
                        id=viewer_id,
                        email=f"mig-viewer-{uuid.uuid4().hex[:8]}@example.com",
                        display_name="Người xem",
                        password_hash="x",
                    ),
                ]
            )
            session.flush()
            session.add(
                Meeting(
                    id=meeting_id,
                    owner_id=owner_id,
                    title="Họp có sẵn trước 0011",
                    source="upload",
                    status="ready",
                )
            )
            session.commit()

        # Nâng lên 0011 và chèn dữ liệu vào cả 3 bảng mới
        command.upgrade(cfg, "0011_groups_and_shares")
        tables_after_up = set(inspect(engine).get_table_names())
        assert {"groups", "group_members", "meeting_shares"}.issubset(tables_after_up)

        with Session(engine) as session:
            group = Group(id=str(uuid.uuid4()), name="Nhóm sản phẩm", owner_id=owner_id)
            session.add(group)
            session.flush()
            session.add_all(
                [
                    GroupMember(group_id=group.id, user_id=owner_id),
                    GroupMember(group_id=group.id, user_id=viewer_id),
                    MeetingShare(meeting_id=meeting_id, group_id=group.id),
                    MeetingShare(meeting_id=meeting_id, user_id=viewer_id),
                ]
            )
            session.commit()

        # Hạ cấp về 0010 khi 3 bảng mới đang có dữ liệu -> không lỗi và giữ dữ liệu cũ
        command.downgrade(cfg, "0010_job_claim_id")
        tables_after_down = set(inspect(engine).get_table_names())
        assert not ({"groups", "group_members", "meeting_shares"} & tables_after_down)

        with Session(engine) as session:
            assert session.get(User, owner_id) is not None
            assert session.get(User, viewer_id) is not None
            kept_meeting = session.get(Meeting, meeting_id)
            assert kept_meeting is not None
            assert kept_meeting.title == "Họp có sẵn trước 0011"

        # Nâng lại lên head để chứng minh có thể re-apply sạch
        command.upgrade(cfg, "head")
        tables_after_reup = set(inspect(engine).get_table_names())
        assert {"groups", "group_members", "meeting_shares"}.issubset(tables_after_reup)
    finally:
        command.downgrade(cfg, "base")
        engine.dispose()
