"""Lưu SHA-256 của nội dung yêu cầu idempotency (BE-05, RT-10)."""

import sqlalchemy as sa

from alembic import op

revision = "0008_idempotency_request_hash"
down_revision = "0007_jobs_started_finished"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Thêm dấu nội dung; bản ghi cũ NULL vẫn được phát lại."""
    op.add_column(
        "idempotency_keys", sa.Column("request_hash", sa.String(length=64), nullable=True)
    )


def downgrade() -> None:
    """Bỏ dấu nội dung khi quay về schema cũ."""
    op.drop_column("idempotency_keys", "request_hash")
