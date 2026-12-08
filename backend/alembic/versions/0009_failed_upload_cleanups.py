"""Lưu dấu dọn lại tệp tải lên thất bại (BE-04, BE-18)."""

import sqlalchemy as sa

from alembic import op

revision = "0009_failed_upload_cleanups"
down_revision = "0008_idempotency_request_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Tạo bảng theo dõi tệp còn sót sau khi tải lên thất bại."""
    op.create_table(
        "failed_upload_cleanups",
        sa.Column("meeting_id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_index("ix_failed_upload_cleanups_owner_id", "failed_upload_cleanups", ["owner_id"])


def downgrade() -> None:
    """Bỏ bảng theo dõi sau khi đã dọn hết các mục đang chờ."""
    op.drop_index("ix_failed_upload_cleanups_owner_id", table_name="failed_upload_cleanups")
    op.drop_table("failed_upload_cleanups")
