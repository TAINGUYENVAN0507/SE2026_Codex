"""Dịch vụ nghiệp vụ cho nhóm người dùng và thành viên nhóm (BE-20)."""

import logging

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.conversation import Conversation, ConversationRead, Message
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.user import User
from app.schemas.group import (
    GROUP_MAX_MEMBERS,
    GroupDetailOut,
    GroupListOut,
    GroupMemberOut,
    GroupOut,
)
from app.services.meetings.access import owned_by

logger = logging.getLogger("backend.services.groups")


def _member_count(db: Session, group_id: str) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(GroupMember).where(GroupMember.group_id == group_id)
        )
        or 0
    )


def _group_not_found() -> APIError:
    return APIError(
        code="GROUP_NOT_FOUND",
        message="Không tìm thấy nhóm được yêu cầu.",
        status_code=status.HTTP_404_NOT_FOUND,
    )


def _forbidden_owner_only() -> APIError:
    return APIError(
        code="FORBIDDEN",
        message="Chỉ chủ nhóm mới có quyền thực hiện thao tác này.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


def _require_group_member(
    db: Session,
    group_id: str,
    user_id: str,
    *,
    lock: bool = False,
    owner_only: bool = False,
) -> Group:
    """Tải nhóm (tùy chọn khóa hàng groups) và kiểm tra tư cách thành viên / chủ nhóm."""
    stmt = select(Group).where(Group.id == group_id)
    if lock:
        stmt = stmt.with_for_update()
    group = db.execute(stmt).scalar_one_or_none()
    if group is None:
        raise _group_not_found()

    is_member = (
        db.scalar(
            select(GroupMember.user_id).where(
                GroupMember.group_id == group.id,
                GroupMember.user_id == user_id,
            )
        )
        is not None
    )
    if not is_member:
        if lock:
            db.rollback()
        raise _group_not_found()

    if owner_only and group.owner_id != user_id:
        if lock:
            db.rollback()
        raise _forbidden_owner_only()

    return group


def _to_group_out(group: Group, *, member_count: int, current_user_id: str) -> GroupOut:
    return GroupOut(
        id=group.id,
        name=group.name,
        member_count=member_count,
        is_owner=group.owner_id == current_user_id,
        created_at=group.created_at,
    )


def list_user_groups(db: Session, current_user_id: str) -> GroupListOut:
    """Liệt kê tất cả nhóm mà người dùng đang tham gia, mới tạo đứng trước."""
    member_count_col = (
        select(func.count(GroupMember.user_id))
        .where(GroupMember.group_id == Group.id)
        .correlate(Group)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Group, member_count_col)
        .join(GroupMember, GroupMember.group_id == Group.id)
        .where(GroupMember.user_id == current_user_id)
        .order_by(Group.created_at.desc(), Group.id.desc())
    ).all()
    items = [
        _to_group_out(group, member_count=int(count or 0), current_user_id=current_user_id)
        for group, count in rows
    ]
    return GroupListOut(items=items)


def _cleanup_group_conversations_sqlite(db: Session, group_id: str) -> None:
    """Dọn hội thoại nhóm trên SQLite khi không bật PRAGMA foreign_keys=ON."""
    conv_ids = list(
        db.scalars(select(Conversation.id).where(Conversation.group_id == group_id)).all()
    )
    if not conv_ids:
        return
    db.execute(delete(ConversationRead).where(ConversationRead.conversation_id.in_(conv_ids)))
    db.execute(delete(Message).where(Message.conversation_id.in_(conv_ids)))
    db.execute(delete(Conversation).where(Conversation.id.in_(conv_ids)))


def create_user_group(db: Session, current_user_id: str, name: str) -> GroupOut:
    """Tạo nhóm mới; người tạo là chủ nhóm, thành viên đầu tiên và có sẵn hội thoại nhóm."""
    group = Group(name=name, owner_id=current_user_id)
    db.add(group)
    db.flush()
    db.add(GroupMember(group_id=group.id, user_id=current_user_id))
    db.add(Conversation(group_id=group.id, last_seq=0))
    db.commit()
    db.refresh(group)
    logger.info("Đã tạo nhóm: group_id=%s owner_id=%s", group.id, current_user_id)
    return _to_group_out(group, member_count=1, current_user_id=current_user_id)


def get_group_detail(db: Session, group_id: str, current_user_id: str) -> GroupDetailOut:
    """Trả về thông tin nhóm và danh sách thành viên theo thứ tự vào nhóm."""
    group = _require_group_member(db, group_id, current_user_id)
    member_rows = db.execute(
        select(GroupMember, User)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group.id)
        .order_by(GroupMember.joined_at.asc(), GroupMember.user_id.asc())
    ).all()
    members = [
        GroupMemberOut(
            user_id=member.user_id,
            display_name=user.display_name,
            email=user.email,
            is_owner=member.user_id == group.owner_id,
            joined_at=member.joined_at,
        )
        for member, user in member_rows
    ]
    return GroupDetailOut(
        id=group.id,
        name=group.name,
        member_count=len(members),
        is_owner=group.owner_id == current_user_id,
        created_at=group.created_at,
        members=members,
    )


def rename_user_group(db: Session, group_id: str, current_user_id: str, name: str) -> GroupOut:
    """Đổi tên nhóm (chỉ chủ nhóm)."""
    group = _require_group_member(db, group_id, current_user_id, lock=True, owner_only=True)
    group.name = name
    count = _member_count(db, group.id)
    db.commit()
    db.refresh(group)
    logger.info("Đã đổi tên nhóm: group_id=%s actor_id=%s", group.id, current_user_id)
    return _to_group_out(group, member_count=count, current_user_id=current_user_id)


def delete_user_group(db: Session, group_id: str, current_user_id: str) -> None:
    """Xóa nhóm cùng mọi thành viên, lượt chia sẻ và hội thoại của nhóm (chỉ chủ nhóm)."""
    group = _require_group_member(db, group_id, current_user_id, lock=True, owner_only=True)
    if db.get_bind().dialect.name != "postgresql":
        _cleanup_group_conversations_sqlite(db, group.id)
        db.execute(delete(MeetingShare).where(MeetingShare.group_id == group.id))
        db.execute(delete(GroupMember).where(GroupMember.group_id == group.id))
    db.delete(group)
    db.commit()
    logger.info("Đã xóa nhóm: group_id=%s actor_id=%s", group_id, current_user_id)


def add_member_by_email(
    db: Session, group_id: str, current_user_id: str, email: str
) -> GroupMemberOut:
    """Thêm thành viên vào nhóm bằng email đã đăng ký (khóa hàng groups trước)."""
    group = _require_group_member(db, group_id, current_user_id, lock=True, owner_only=True)

    target = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if target is None:
        db.rollback()
        raise APIError(
            code="USER_NOT_FOUND",
            message="Không tìm thấy tài khoản với email này.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    existing = db.scalar(
        select(GroupMember.user_id).where(
            GroupMember.group_id == group.id,
            GroupMember.user_id == target.id,
        )
    )
    if existing is not None:
        db.rollback()
        raise APIError(
            code="ALREADY_GROUP_MEMBER",
            message="Người dùng này đã ở trong nhóm.",
            status_code=status.HTTP_409_CONFLICT,
        )

    current_count = _member_count(db, group.id)
    if current_count >= GROUP_MAX_MEMBERS:
        db.rollback()
        raise APIError(
            code="GROUP_FULL",
            message=f"Nhóm đã đạt giới hạn {GROUP_MAX_MEMBERS} thành viên.",
            status_code=status.HTTP_409_CONFLICT,
        )

    member = GroupMember(group_id=group.id, user_id=target.id)
    try:
        with db.begin_nested():
            db.add(member)
            db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise APIError(
            code="ALREADY_GROUP_MEMBER",
            message="Người dùng này đã ở trong nhóm.",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc

    # Người mới vào nhóm bắt đầu mốc đọc từ last_seq hiện tại để tin cũ không tính là chưa đọc.
    group_conv = db.execute(
        select(Conversation).where(Conversation.group_id == group.id)
    ).scalar_one_or_none()
    if group_conv is not None:
        existing_read = db.execute(
            select(ConversationRead).where(
                ConversationRead.conversation_id == group_conv.id,
                ConversationRead.user_id == target.id,
            )
        ).scalar_one_or_none()
        if existing_read is None:
            db.add(
                ConversationRead(
                    conversation_id=group_conv.id,
                    user_id=target.id,
                    last_read_seq=group_conv.last_seq,
                )
            )
        elif group_conv.last_seq > existing_read.last_read_seq:
            existing_read.last_read_seq = group_conv.last_seq

    db.commit()
    db.refresh(member)
    logger.info("Đã thêm thành viên vào nhóm: group_id=%s user_id=%s", group.id, target.id)
    return GroupMemberOut(
        user_id=target.id,
        display_name=target.display_name,
        email=target.email,
        is_owner=False,
        joined_at=member.joined_at,
    )


def remove_member_from_group(
    db: Session, group_id: str, target_user_id: str, current_user_id: str
) -> None:
    """Xóa thành viên hoặc tự rời nhóm, dọn lượt chia sẻ của người đó và chuyển chủ nếu cần."""
    group = _require_group_member(db, group_id, current_user_id, lock=True)

    is_self = target_user_id == current_user_id
    if not is_self and group.owner_id != current_user_id:
        db.rollback()
        raise _forbidden_owner_only()

    target_membership = db.execute(
        select(GroupMember).where(
            GroupMember.group_id == group.id,
            GroupMember.user_id == target_user_id,
        )
    ).scalar_one_or_none()
    if target_membership is None:
        db.rollback()
        raise APIError(
            code="USER_NOT_FOUND",
            message="Người dùng này không ở trong nhóm.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # Xóa mọi lượt chia sẻ của thành viên rời đi đối với nhóm này.
    db.execute(
        delete(MeetingShare).where(
            MeetingShare.group_id == group.id,
            MeetingShare.meeting_id.in_(select(Meeting.id).where(owned_by(target_user_id))),
        )
    )
    db.delete(target_membership)
    db.flush()

    if group.owner_id == target_user_id:
        next_owner_id = db.scalar(
            select(GroupMember.user_id)
            .where(GroupMember.group_id == group.id)
            .order_by(GroupMember.joined_at.asc(), GroupMember.user_id.asc())
            .limit(1)
        )
        if next_owner_id is not None:
            group.owner_id = next_owner_id
        else:
            if db.get_bind().dialect.name != "postgresql":
                _cleanup_group_conversations_sqlite(db, group.id)
                db.execute(delete(MeetingShare).where(MeetingShare.group_id == group.id))
                db.execute(delete(GroupMember).where(GroupMember.group_id == group.id))
            db.delete(group)

    db.commit()
    logger.info(
        "Đã xóa thành viên khỏi nhóm: group_id=%s user_id=%s actor_id=%s",
        group_id,
        target_user_id,
        current_user_id,
    )
