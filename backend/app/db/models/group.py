"""Model SQLAlchemy cho bảng groups và group_members (BE-20)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Group(Base):
    """Nhóm người dùng để chia sẻ cuộc họp và trò chuyện chung."""

    __tablename__ = "groups"
    __table_args__ = (
        CheckConstraint("length(trim(name)) >= 1", name="ck_groups_name_not_blank"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="UUID định danh duy nhất của nhóm",
    )
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Tên nhóm (1-100 ký tự)",
    )
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="ID chủ nhóm hiện tại",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        comment="Thời điểm tạo nhóm UTC",
    )

    members: Mapped[list["GroupMember"]] = relationship(
        "GroupMember",
        back_populates="group",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class GroupMember(Base):
    """Thành viên thuộc một nhóm."""

    __tablename__ = "group_members"
    __table_args__ = (Index("ix_group_members_user_id", "user_id"),)

    group_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("groups.id", ondelete="CASCADE"),
        primary_key=True,
        comment="ID nhóm",
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        comment="ID người dùng là thành viên",
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        comment="Thời điểm tham gia nhóm UTC",
    )

    group: Mapped["Group"] = relationship("Group", back_populates="members")

