"""Kiểm tra quyền truy cập cuộc họp tập trung tại một điểm duy nhất (BE-20, PRIV-12)."""

from typing import Any, Literal

from fastapi import status
from sqlalchemy import ColumnElement, and_, exists, or_, select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.group import GroupMember
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.services.meetings.locking import acquire_meeting_lock

Access = Literal["owner", "viewer"]

_DEFAULT_NOT_FOUND_MESSAGE = "Không tìm thấy cuộc họp được yêu cầu."


def owned_by(user_id: str) -> ColumnElement[bool]:
    """Điều kiện SQL lọc các cuộc họp thuộc quyền sở hữu của người dùng."""
    return Meeting.owner_id == user_id


def shared_with(user_id: str) -> ColumnElement[bool]:
    """Điều kiện SQL: cuộc họp được chia sẻ trực tiếp hoặc qua nhóm người dùng đang tham gia."""
    direct = exists(
        select(1).where(
            MeetingShare.meeting_id == Meeting.id,
            MeetingShare.user_id == user_id,
        )
    )
    via_group = exists(
        select(1)
        .select_from(MeetingShare)
        .join(GroupMember, GroupMember.group_id == MeetingShare.group_id)
        .where(
            MeetingShare.meeting_id == Meeting.id,
            GroupMember.user_id == user_id,
        )
    )
    return or_(direct, via_group)


def shared_only_with(user_id: str) -> ColumnElement[bool]:
    """Điều kiện SQL cho danh sách cuộc họp người khác chia sẻ với người dùng."""
    return and_(Meeting.owner_id != user_id, shared_with(user_id))


def readable_by(user_id: str) -> ColumnElement[bool]:
    """Điều kiện SQL cho mọi cuộc họp mà người dùng có quyền đọc (chủ hoặc người xem)."""
    return or_(owned_by(user_id), shared_with(user_id))


def _is_viewer(db: Session, meeting_id: str, user_id: str) -> bool:
    """Kiểm tra người dùng có phải người xem của cuộc họp không (trực tiếp hoặc qua nhóm)."""
    direct = exists(
        select(1).where(
            MeetingShare.meeting_id == meeting_id,
            MeetingShare.user_id == user_id,
        )
    )
    via_group = exists(
        select(1)
        .select_from(MeetingShare)
        .join(GroupMember, GroupMember.group_id == MeetingShare.group_id)
        .where(
            MeetingShare.meeting_id == meeting_id,
            GroupMember.user_id == user_id,
        )
    )
    return bool(db.scalar(select(or_(direct, via_group))))


def _authorize_meeting(
    db: Session,
    meeting: Meeting | None,
    user_id: str,
    *,
    need: Literal["read", "write"],
    locked: bool = False,
    not_found_code: str = "MEETING_NOT_FOUND",
    not_found_message: str = _DEFAULT_NOT_FOUND_MESSAGE,
) -> tuple[Meeting, Access]:
    """Xác định vai trò với cuộc họp. Chủ cuộc họp không phát sinh thêm truy vấn nào."""
    if meeting is None:
        raise APIError(
            code=not_found_code,
            message=not_found_message,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if meeting.owner_id == user_id:
        return meeting, "owner"

    viewer = _is_viewer(db, meeting.id, user_id)
    if locked:
        # Nhả khóa hàng cuộc họp ngay khi người gọi không phải chủ sở hữu.
        db.rollback()
    if viewer:
        if need == "write":
            raise APIError(
                code="FORBIDDEN",
                message="Bạn chỉ có quyền xem cuộc họp này.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return meeting, "viewer"

    raise APIError(
        code=not_found_code,
        message=not_found_message,
        status_code=status.HTTP_404_NOT_FOUND,
    )


def require_meeting(
    db: Session,
    meeting_id: str,
    user_id: str,
    *,
    need: Literal["read", "write"],
    lock: bool = False,
    not_found_code: str = "MEETING_NOT_FOUND",
    not_found_message: str = _DEFAULT_NOT_FOUND_MESSAGE,
) -> tuple[Meeting, Access]:
    """Tải và kiểm tra quyền đối với một cuộc họp (tùy chọn khóa hàng cho đường ghi)."""
    stmt = select(Meeting).where(Meeting.id == meeting_id)
    if lock:
        meeting = acquire_meeting_lock(db, stmt.with_for_update())
    else:
        meeting = db.execute(stmt).scalar_one_or_none()
    return _authorize_meeting(
        db,
        meeting,
        user_id,
        need=need,
        locked=lock and meeting is not None,
        not_found_code=not_found_code,
        not_found_message=not_found_message,
    )


def require_meeting_with_columns(
    db: Session,
    meeting_id: str,
    user_id: str,
    *columns: Any,
    need: Literal["read", "write"] = "read",
    not_found_code: str = "MEETING_NOT_FOUND",
    not_found_message: str = _DEFAULT_NOT_FOUND_MESSAGE,
) -> tuple[Meeting, Access, tuple[Any, ...]]:
    """Tải cuộc họp kèm các cột phụ trong cùng câu SELECT để giữ ngân sách truy vấn."""
    row = db.execute(select(Meeting, *columns).where(Meeting.id == meeting_id)).one_or_none()
    if row is None:
        raise APIError(
            code=not_found_code,
            message=not_found_message,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    meeting = row[0]
    meeting, access = _authorize_meeting(
        db,
        meeting,
        user_id,
        need=need,
        not_found_code=not_found_code,
        not_found_message=not_found_message,
    )
    return meeting, access, tuple(row[1:])


def require_job(
    db: Session,
    job_id: str,
    user_id: str,
) -> tuple[Job, Meeting, Access]:
    """Tải job cùng cuộc họp cha trong 1 truy vấn và kiểm tra quyền đọc."""
    row = db.execute(
        select(Job, Meeting).join(Meeting, Meeting.id == Job.meeting_id).where(Job.id == job_id)
    ).one_or_none()
    if row is None:
        raise APIError(
            code="NOT_FOUND",
            message="Không tìm thấy tiến trình xử lý.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    job, meeting = row
    meeting, access = _authorize_meeting(
        db,
        meeting,
        user_id,
        need="read",
        not_found_code="NOT_FOUND",
        not_found_message="Không tìm thấy tiến trình xử lý.",
    )
    return job, meeting, access
