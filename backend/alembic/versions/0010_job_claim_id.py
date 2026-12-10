"""Nhận diện riêng từng lượt giữ lease của job (BE-08)."""

import sqlalchemy as sa

from alembic import op

revision = "0010_job_claim_id"
down_revision = "0009_failed_upload_cleanups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Thêm mã claim cho các lượt nhận việc mới."""
    op.add_column("jobs", sa.Column("claim_id", sa.String(36), nullable=True))


def downgrade() -> None:
    """Bỏ mã claim khỏi bảng jobs."""
    op.drop_column("jobs", "claim_id")
