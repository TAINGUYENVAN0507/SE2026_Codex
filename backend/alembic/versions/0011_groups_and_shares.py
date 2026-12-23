"""Thêm bảng groups, group_members và meeting_shares (BE-20)."""

import sqlalchemy as sa

from alembic import op

revision = "0011_groups_and_shares"
down_revision = "0010_job_claim_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Tạo bảng nhóm, thành viên nhóm và lượt chia sẻ cuộc họp."""
    op.create_table(
        "groups",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("length(trim(name)) >= 1", name="ck_groups_name_not_blank"),
    )
    op.create_index("ix_groups_owner_id", "groups", ["owner_id"])

    op.create_table(
        "group_members",
        sa.Column(
            "group_id",
            sa.String(36),
            sa.ForeignKey("groups.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_group_members_user_id", "group_members", ["user_id"])

    op.create_table(
        "meeting_shares",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "meeting_id",
            sa.String(36),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "group_id",
            sa.String(36),
            sa.ForeignKey("groups.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "(group_id IS NOT NULL AND user_id IS NULL) "
            "OR (group_id IS NULL AND user_id IS NOT NULL)",
            name="ck_meeting_shares_exactly_one_target",
        ),
        sa.UniqueConstraint("meeting_id", "group_id", name="uq_meeting_shares_meeting_group"),
        sa.UniqueConstraint("meeting_id", "user_id", name="uq_meeting_shares_meeting_user"),
    )
    op.create_index("ix_meeting_shares_meeting_id", "meeting_shares", ["meeting_id"])
    op.create_index("ix_meeting_shares_group_id", "meeting_shares", ["group_id"])
    op.create_index("ix_meeting_shares_user_id", "meeting_shares", ["user_id"])


def downgrade() -> None:
    """Gỡ bỏ các bảng chia sẻ và nhóm theo thứ tự phụ thuộc ngược."""
    op.drop_index("ix_meeting_shares_user_id", table_name="meeting_shares")
    op.drop_index("ix_meeting_shares_group_id", table_name="meeting_shares")
    op.drop_index("ix_meeting_shares_meeting_id", table_name="meeting_shares")
    op.drop_table("meeting_shares")

    op.drop_index("ix_group_members_user_id", table_name="group_members")
    op.drop_table("group_members")

    op.drop_index("ix_groups_owner_id", table_name="groups")
    op.drop_table("groups")
