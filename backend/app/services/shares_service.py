"""Dịch vụ nghiệp vụ cho lượt chia sẻ cuộc họp (BE-20)."""

import logging
import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.group import Group, GroupMember
from app.db.models.meeting_share import MeetingShare
from app.db.models.user import User
from app.schemas.auth import UserOut
from app.schemas.share import ShareGroupOut, ShareListOut, ShareOut
from app.services.meetings.access import require_meeting

logger = logging.getLogger("backend.services.shares")


def _to_share_out(
    share: MeetingShare,
    *,
    group: Group | None = None,
    user: User | None = None,
) -> ShareOut:
    if share.group_id is not None:
        assert group is not None
        return ShareOut(
            id=share.id,
            kind="group",
            group=ShareGroupOut(id=group.id, name=group.name),
            user=None,
            created_at=share.created_at,
        )
    assert user is not None
    return ShareOut(
        id=share.id,
        kind="user",
        group=None,
        user=UserOut(id=user.id, email=user.email, display_name=user.display_name),
        created_at=share.created_at,
    )


def ensure_share_in_tx(
    db: Session,
    *,
    meeting_id: str,
    group_id: str | None = None,
    user_id: str | None = None,
) -> tuple[MeetingShare, bool]:
    """Đảm bảo lượt chia sẻ tồn tại trong giao dịch hiện tại (không commit).

    Dùng lại cho cả API chia sẻ trực tiếp lẫn bước gửi thẻ cuộc họp trong chat để
    lượt chia sẻ và tin nhắn commit/rollback nguyên tử cùng nhau.
    """
    assert (group_id is None) != (user_id is None)

    if group_id is not None:
        if db.get_bind().dialect.name == "postgresql":
            inserted_id = db.scalar(
                pg_insert(MeetingShare)
                .values(
                    id=str(uuid.uuid4()), meeting_id=meeting_id, group_id=group_id, user_id=None
                )
                .on_conflict_do_nothing(constraint="uq_meeting_shares_meeting_group")
                .returning(MeetingShare.id)
            )
            if inserted_id is None:
                existing = db.execute(
                    select(MeetingShare).where(
                        MeetingShare.meeting_id == meeting_id,
                        MeetingShare.group_id == group_id,
                    )
                ).scalar_one()
                return existing, False
            created_row = db.get(MeetingShare, inserted_id)
            assert created_row is not None
            return created_row, True

        existing = db.execute(
            select(MeetingShare).where(
                MeetingShare.meeting_id == meeting_id,
                MeetingShare.group_id == group_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

        share = MeetingShare(meeting_id=meeting_id, group_id=group_id, user_id=None)
        try:
            with db.begin_nested():
                db.add(share)
                db.flush()
        except IntegrityError:
            existing = db.execute(
                select(MeetingShare).where(
                    MeetingShare.meeting_id == meeting_id,
                    MeetingShare.group_id == group_id,
                )
            ).scalar_one_or_none()
            if existing is None:
                raise
            return existing, False
        return share, True

    assert user_id is not None
    if db.get_bind().dialect.name == "postgresql":
        inserted_id = db.scalar(
            pg_insert(MeetingShare)
            .values(id=str(uuid.uuid4()), meeting_id=meeting_id, group_id=None, user_id=user_id)
            .on_conflict_do_nothing(constraint="uq_meeting_shares_meeting_user")
            .returning(MeetingShare.id)
        )
        if inserted_id is None:
            existing = db.execute(
                select(MeetingShare).where(
                    MeetingShare.meeting_id == meeting_id,
                    MeetingShare.user_id == user_id,
                )
            ).scalar_one()
            return existing, False
        created_row = db.get(MeetingShare, inserted_id)
        assert created_row is not None
        return created_row, True

    existing = db.execute(
        select(MeetingShare).where(
            MeetingShare.meeting_id == meeting_id,
            MeetingShare.user_id == user_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    share = MeetingShare(meeting_id=meeting_id, group_id=None, user_id=user_id)
    try:
        with db.begin_nested():
            db.add(share)
            db.flush()
    except IntegrityError:
        existing = db.execute(
            select(MeetingShare).where(
                MeetingShare.meeting_id == meeting_id,
                MeetingShare.user_id == user_id,
            )
        ).scalar_one_or_none()
        if existing is None:
            raise
        return existing, False
    return share, True


def list_meeting_shares(db: Session, meeting_id: str, current_user_id: str) -> ShareListOut:
    """Liệt kê tất cả lượt chia sẻ của cuộc họp, mới nhất trước (chỉ chủ cuộc họp)."""
    meeting, _ = require_meeting(db, meeting_id, current_user_id, need="write")
    rows = db.execute(
        select(MeetingShare, Group, User)
        .outerjoin(Group, Group.id == MeetingShare.group_id)
        .outerjoin(User, User.id == MeetingShare.user_id)
        .where(MeetingShare.meeting_id == meeting.id)
        .order_by(MeetingShare.created_at.desc(), MeetingShare.id.desc())
    ).all()
    items = [_to_share_out(share, group=group, user=user) for share, group, user in rows]
    return ShareListOut(items=items)


def create_meeting_share(
    db: Session,
    meeting_id: str,
    current_user_id: str,
    *,
    group_id: str | None = None,
    email: str | None = None,
) -> tuple[ShareOut, bool]:
    """Tạo lượt chia sẻ cuộc họp cho nhóm hoặc người dùng.

    Returns:
        Tuple (ShareOut, created): created=True nếu mới tạo (201), False nếu đã có sẵn (200).
    """
    meeting, _ = require_meeting(db, meeting_id, current_user_id, need="write")

    if group_id is not None:
        # Khóa hàng groups trước để đồng bộ với xóa thành viên và tạo lượt chia sẻ song song.
        group = db.execute(
            select(Group).where(Group.id == group_id).with_for_update()
        ).scalar_one_or_none()
        if group is None:
            raise APIError(
                code="GROUP_NOT_FOUND",
                message="Không tìm thấy nhóm được yêu cầu.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        is_member = (
            db.scalar(
                select(GroupMember.user_id).where(
                    GroupMember.group_id == group.id,
                    GroupMember.user_id == current_user_id,
                )
            )
            is not None
        )
        if not is_member:
            db.rollback()
            raise APIError(
                code="GROUP_NOT_FOUND",
                message="Không tìm thấy nhóm được yêu cầu.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        existing = db.execute(
            select(MeetingShare).where(
                MeetingShare.meeting_id == meeting.id,
                MeetingShare.group_id == group.id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            db.commit()
            return _to_share_out(existing, group=group), False

        if db.get_bind().dialect.name == "postgresql":
            share_id = str(uuid.uuid4())
            inserted_id = db.scalar(
                pg_insert(MeetingShare)
                .values(id=share_id, meeting_id=meeting.id, group_id=group.id, user_id=None)
                .on_conflict_do_nothing(constraint="uq_meeting_shares_meeting_group")
                .returning(MeetingShare.id)
            )
            if inserted_id is None:
                existing = db.execute(
                    select(MeetingShare).where(
                        MeetingShare.meeting_id == meeting.id,
                        MeetingShare.group_id == group.id,
                    )
                ).scalar_one()
                db.commit()
                return _to_share_out(existing, group=group), False
            share = db.get(MeetingShare, inserted_id)
            assert share is not None
        else:
            share = MeetingShare(meeting_id=meeting.id, group_id=group.id, user_id=None)
            try:
                with db.begin_nested():
                    db.add(share)
                    db.flush()
            except IntegrityError:
                existing = db.execute(
                    select(MeetingShare).where(
                        MeetingShare.meeting_id == meeting.id,
                        MeetingShare.group_id == group.id,
                    )
                ).scalar_one_or_none()
                if existing is None:
                    db.rollback()
                    raise
                db.commit()
                return _to_share_out(existing, group=group), False

        db.commit()
        db.refresh(share)
        logger.info(
            "Đã chia sẻ cuộc họp cho nhóm: meeting_id=%s group_id=%s share_id=%s",
            meeting.id,
            group.id,
            share.id,
        )
        return _to_share_out(share, group=group), True

    assert email is not None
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
            message="Không thể chia sẻ cuộc họp cho chính mình.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    existing = db.execute(
        select(MeetingShare).where(
            MeetingShare.meeting_id == meeting.id,
            MeetingShare.user_id == target.id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return _to_share_out(existing, user=target), False

    if db.get_bind().dialect.name == "postgresql":
        share_id = str(uuid.uuid4())
        inserted_id = db.scalar(
            pg_insert(MeetingShare)
            .values(id=share_id, meeting_id=meeting.id, group_id=None, user_id=target.id)
            .on_conflict_do_nothing(constraint="uq_meeting_shares_meeting_user")
            .returning(MeetingShare.id)
        )
        if inserted_id is None:
            existing = db.execute(
                select(MeetingShare).where(
                    MeetingShare.meeting_id == meeting.id,
                    MeetingShare.user_id == target.id,
                )
            ).scalar_one()
            db.commit()
            return _to_share_out(existing, user=target), False
        share = db.get(MeetingShare, inserted_id)
        assert share is not None
    else:
        share = MeetingShare(meeting_id=meeting.id, group_id=None, user_id=target.id)
        try:
            with db.begin_nested():
                db.add(share)
                db.flush()
        except IntegrityError:
            existing = db.execute(
                select(MeetingShare).where(
                    MeetingShare.meeting_id == meeting.id,
                    MeetingShare.user_id == target.id,
                )
            ).scalar_one_or_none()
            if existing is None:
                db.rollback()
                raise
            db.commit()
            return _to_share_out(existing, user=target), False

    db.commit()
    db.refresh(share)
    logger.info(
        "Đã chia sẻ cuộc họp cho người dùng: meeting_id=%s target_user_id=%s share_id=%s",
        meeting.id,
        target.id,
        share.id,
    )
    return _to_share_out(share, user=target), True


def revoke_meeting_share(db: Session, meeting_id: str, share_id: str, current_user_id: str) -> None:
    """Thu hồi một lượt chia sẻ của cuộc họp (chỉ chủ cuộc họp)."""
    meeting, _ = require_meeting(db, meeting_id, current_user_id, need="write")
    share = db.execute(
        select(MeetingShare).where(
            MeetingShare.id == share_id,
            MeetingShare.meeting_id == meeting.id,
        )
    ).scalar_one_or_none()
    if share is None:
        raise APIError(
            code="SHARE_NOT_FOUND",
            message="Không tìm thấy lượt chia sẻ thuộc cuộc họp này.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    db.delete(share)
    db.commit()
    logger.info("Đã thu hồi lượt chia sẻ: meeting_id=%s share_id=%s", meeting.id, share_id)
