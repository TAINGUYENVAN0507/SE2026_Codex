"""Đọc trạng thái hiện hành của artifact từ cơ sở dữ liệu."""

from sqlalchemy import case, func, select
from sqlalchemy.sql import ColumnElement

from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.services.retention import ACTIVE_JOB_STATUSES


def meeting_summary_status() -> ColumnElement[str]:
    """Lấy trạng thái tóm tắt cho hàng Meeting của truy vấn bên ngoài."""
    persisted_status = (
        select(Summary.status).where(Summary.meeting_id == Meeting.id).scalar_subquery()
    )
    active_job = (
        select(Job.id)
        .where(Job.meeting_id == Meeting.id, Job.status.in_(ACTIVE_JOB_STATUSES))
        .exists()
    )
    return func.coalesce(
        persisted_status,
        case(
            (active_job, "pending"),
            (Meeting.status.in_(("failed", "partial")), "failed"),
            else_="pending",
        ),
    )
