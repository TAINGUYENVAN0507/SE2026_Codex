"""Thêm bảng conversations, messages, conversation_reads và tạo hội thoại cho nhóm đã có (BE-21)."""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0012_conversations_and_messages"
down_revision = "0011_groups_and_shares"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Tạo bảng hội thoại, tin nhắn, mốc đã đọc và backfill hội thoại cho các nhóm đã có."""
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "group_id",
            sa.String(36),
            sa.ForeignKey("groups.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_a_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_b_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("last_seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "(group_id IS NOT NULL AND user_a_id IS NULL AND user_b_id IS NULL) "
            "OR (group_id IS NULL AND user_a_id IS NOT NULL AND user_b_id IS NOT NULL "
            "AND user_a_id < user_b_id)",
            name="ck_conversations_kind_and_pair",
        ),
        sa.UniqueConstraint("group_id", name="uq_conversations_group_id"),
        sa.UniqueConstraint("user_a_id", "user_b_id", name="uq_conversations_direct_pair"),
    )
    op.create_index("ix_conversations_user_a_id", "conversations", ["user_a_id"])
    op.create_index("ix_conversations_user_b_id", "conversations", ["user_b_id"])
    op.create_index("ix_conversations_last_message_at", "conversations", ["last_message_at"])

    op.create_table(
        "messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column(
            "sender_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("body", sa.String(2000), nullable=True),
        sa.Column(
            "meeting_id",
            sa.String(36),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("client_message_id", sa.String(36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("seq >= 1", name="ck_messages_seq_positive"),
        sa.CheckConstraint("kind IN ('text', 'meeting')", name="ck_messages_kind"),
        sa.CheckConstraint(
            "(kind = 'text' AND body IS NOT NULL AND length(trim(body)) >= 1 "
            "AND meeting_id IS NULL) OR (kind = 'meeting' AND body IS NULL)",
            name="ck_messages_content_by_kind",
        ),
        sa.UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
        sa.UniqueConstraint(
            "conversation_id",
            "sender_id",
            "client_message_id",
            name="uq_messages_client_dedup",
        ),
    )
    op.create_index("ix_messages_sender_created_at", "messages", ["sender_id", "created_at"])
    op.create_index("ix_messages_meeting_id", "messages", ["meeting_id"])

    op.create_table(
        "conversation_reads",
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("last_read_seq", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_conversation_reads_user_id", "conversation_reads", ["user_id"])

    # Tạo hội thoại tương ứng cho mọi nhóm đã tồn tại trước khi nâng cấp lên 0012.
    conn = op.get_bind()
    existing_groups = conn.execute(sa.text("SELECT id, created_at FROM groups")).fetchall()
    if existing_groups:
        conv_table = sa.table(
            "conversations",
            sa.column("id", sa.String(36)),
            sa.column("group_id", sa.String(36)),
            sa.column("last_seq", sa.Integer),
            sa.column("created_at", sa.DateTime(timezone=True)),
        )
        op.bulk_insert(
            conv_table,
            [
                {
                    "id": str(uuid.uuid4()),
                    "group_id": row[0],
                    "last_seq": 0,
                    "created_at": row[1],
                }
                for row in existing_groups
            ],
        )


def downgrade() -> None:
    """Gỡ bỏ bảng mốc đã đọc, tin nhắn và hội thoại."""
    op.drop_index("ix_conversation_reads_user_id", table_name="conversation_reads")
    op.drop_table("conversation_reads")

    op.drop_index("ix_messages_meeting_id", table_name="messages")
    op.drop_index("ix_messages_sender_created_at", table_name="messages")
    op.drop_table("messages")

    op.drop_index("ix_conversations_last_message_at", table_name="conversations")
    op.drop_index("ix_conversations_user_b_id", table_name="conversations")
    op.drop_index("ix_conversations_user_a_id", table_name="conversations")
    op.drop_table("conversations")
