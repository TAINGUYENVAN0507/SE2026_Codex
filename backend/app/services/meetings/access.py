"""Kiểm tra quyền truy cập cuộc họp tập trung tại một điểm duy nhất (BE-20, PRIV-12)."""

from typing import Any, Literal

from fastapi import status
from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.services.meetings.locking import acquire_meeting_lock

Access = Literal["owner", "viewer"]

_DEFAULT_NOT_FOUND_MESSAGE = "Không tìm thấy cuộc họp được yêu cầu."


def owned_by(user_id: str) -> ColumnElement[bool]:
    """Điều kiện SQL lọc các cuộc họp thuộc quyền sở hữu của người dùng."""
    return Meeting.owner_id == user_id


def readable_by(user_id: str) -> ColumnElement[bool]:
    """Điều kiện SQL cho các cuộc họp người dùng có quyền đọc (tạm giới hạn ở chủ cuộc họp)."""
    return owned_by(user_id)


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
    """Xác định quyền với cuộc họp. Bước refactor này chưa mở quyền cho người xem."""
    _ = need
    if meeting is None or meeting.owner_id != user_id:
        if locked and meeting is not None:
            db.rollback()
        raise APIError(
            code=not_found_code,
            message=not_found_message,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return meeting, "owner"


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
