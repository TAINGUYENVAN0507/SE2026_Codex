"""Model SQLAlchemy cho bảng meeting_shares (BE-20)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MeetingShare(Base):
    """Lượt chia sẻ một cuộc họp cho đúng một nhóm hoặc đúng một người dùng."""

    __tablename__ = "meeting_shares"
    __table_args__ = (
        CheckConstraint(
            "(group_id IS NOT NULL AND user_id IS NULL) "
            "OR (group_id IS NULL AND user_id IS NOT NULL)",
            name="ck_meeting_shares_exactly_one_target",
        ),
        UniqueConstraint("meeting_id", "group_id", name="uq_meeting_shares_meeting_group"),
        UniqueConstraint("meeting_id", "user_id", name="uq_meeting_shares_meeting_user"),
        Index("ix_meeting_shares_meeting_id", "meeting_id"),
        Index("ix_meeting_shares_group_id", "group_id"),
        Index("ix_meeting_shares_user_id", "user_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="UUID định danh lượt chia sẻ",
    )
    meeting_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("meetings.id", ondelete="CASCADE"),
        nullable=False,
        comment="ID cuộc họp được chia sẻ",
    )
    group_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("groups.id", ondelete="CASCADE"),
        nullable=True,
        comment="ID nhóm nhận chia sẻ (null nếu chia sẻ trực tiếp cho người dùng)",
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        comment="ID người dùng nhận chia sẻ trực tiếp (null nếu chia sẻ cho nhóm)",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        comment="Thời điểm chia sẻ UTC",
    )

