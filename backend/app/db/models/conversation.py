"""Model SQLAlchemy cho bảng conversations, messages và conversation_reads (BE-21)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Conversation(Base):
    """Hội thoại hai người (user_a_id < user_b_id) hoặc hội thoại của một nhóm (group_id)."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "(group_id IS NOT NULL AND user_a_id IS NULL AND user_b_id IS NULL) "
            "OR (group_id IS NULL AND user_a_id IS NOT NULL AND user_b_id IS NOT NULL "
            "AND user_a_id < user_b_id)",
            name="ck_conversations_kind_and_pair",
        ),
        UniqueConstraint("group_id", name="uq_conversations_group_id"),
        UniqueConstraint("user_a_id", "user_b_id", name="uq_conversations_direct_pair"),
        Index("ix_conversations_user_a_id", "user_a_id"),
        Index("ix_conversations_user_b_id", "user_b_id"),
        Index("ix_conversations_last_message_at", "last_message_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="UUID định danh hội thoại",
    )
    group_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("groups.id", ondelete="CASCADE"),
        nullable=True,
        comment="ID nhóm nếu là hội thoại nhóm",
    )
    user_a_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        comment="ID nhỏ hơn trong cặp người tham gia hội thoại trực tiếp",
    )
    user_b_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        comment="ID lớn hơn trong cặp người tham gia hội thoại trực tiếp",
    )
    last_seq: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="Số thứ tự tin nhắn lớn nhất đã cấp phát trong hội thoại",
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Thời điểm gửi tin nhắn gần nhất UTC",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        comment="Thời điểm tạo hội thoại UTC",
    )


class Message(Base):
    """Một tin nhắn chữ hoặc thẻ cuộc họp trong hội thoại."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("seq >= 1", name="ck_messages_seq_positive"),
        CheckConstraint("kind IN ('text', 'meeting')", name="ck_messages_kind"),
        CheckConstraint(
            "(kind = 'text' AND body IS NOT NULL AND length(trim(body)) >= 1 "
            "AND meeting_id IS NULL) OR (kind = 'meeting' AND body IS NULL)",
            name="ck_messages_content_by_kind",
        ),
        UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
        UniqueConstraint(
            "conversation_id",
            "sender_id",
            "client_message_id",
            name="uq_messages_client_dedup",
        ),
        Index("ix_messages_sender_created_at", "sender_id", "created_at"),
        Index("ix_messages_meeting_id", "meeting_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="UUID định danh tin nhắn",
    )
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        comment="ID hội thoại chứa tin nhắn",
    )
    seq: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Thứ tự tăng dần trong hội thoại",
    )
    sender_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="ID người gửi tin nhắn",
    )
    kind: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="Loại tin nhắn: text hoặc meeting",
    )
    body: Mapped[str | None] = mapped_column(
        String(2000),
        nullable=True,
        comment="Nội dung chữ thuần (1-2000 ký tự); null khi kind=meeting",
    )
    meeting_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("meetings.id", ondelete="SET NULL"),
        nullable=True,
        comment="ID cuộc họp nếu là thẻ cuộc họp (SET NULL khi cuộc họp bị xóa)",
    )
    client_message_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        comment="UUID chống gửi trùng do client sinh",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        comment="Thời điểm gửi tin nhắn UTC",
    )


class ConversationRead(Base):
    """Mốc seq tin nhắn cuối cùng mà một người dùng đã đọc trong hội thoại."""

    __tablename__ = "conversation_reads"
    __table_args__ = (Index("ix_conversation_reads_user_id", "user_id"),)

    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        primary_key=True,
        comment="ID hội thoại",
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        comment="ID người đọc",
    )
    last_read_seq: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="seq tin nhắn lớn nhất đã đọc (chỉ tăng, không lùi)",
    )
