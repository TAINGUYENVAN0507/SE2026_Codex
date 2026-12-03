"""Khóa hàng cuộc họp có giới hạn chờ để request không giữ kết nối vô hạn (BE-16)."""

import logging

from prometheus_client import Counter
from sqlalchemy import Select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.db.models.meeting import Meeting

logger = logging.getLogger(__name__)
LOCK_TIMEOUTS = Counter("meeting_lock_timeouts_total", "Số request hết hạn chờ khóa hàng cuộc họp")


def acquire_meeting_lock(db: Session, statement: Select) -> Meeting | None:
    """Áp dụng timeout trong transaction hiện tại, chỉ đổi lỗi khóa PostgreSQL thành 503."""
    try:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('lock_timeout', :timeout, true)"),
                {"timeout": f"{get_settings().DB_LOCK_TIMEOUT_MS}ms"},
            )
        return db.execute(statement.execution_options(populate_existing=True)).scalar_one_or_none()
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) != "55P03":
            raise
        # PostgreSQL đã đánh dấu transaction lỗi; rollback trước khi tái sử dụng session.
        db.rollback()
        LOCK_TIMEOUTS.inc()
        logger.warning("Hết hạn chờ khóa cuộc họp", extra={"event": "meeting_lock_timeout"})
        raise APIError(
            code="SERVICE_UNAVAILABLE",
            message="Hệ thống đang bận. Vui lòng thử lại sau ít giây.",
            status_code=503,
            headers={"Retry-After": "2"},
        ) from exc
