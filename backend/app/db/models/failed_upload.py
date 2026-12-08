"""Dấu để dọn lại tệp của một lượt tải lên thất bại (BE-04, BE-18)."""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FailedUploadCleanup(Base):
    """Chỉ lưu ID để định vị tệp và xử lý khi xóa tài khoản."""

    __tablename__ = "failed_upload_cleanups"

    meeting_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
