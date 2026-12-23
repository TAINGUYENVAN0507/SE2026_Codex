"""Kiểm thử migration 0012 của bảng hội thoại và tin nhắn trên PostgreSQL 16 thật (BE-21)."""

import uuid

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from alembic import command
from app.db.models.conversation import Conversation
from app.db.models.group import Group, GroupMember
from app.db.models.user import User
from tests.conftest import get_alembic_config

pytestmark = pytest.mark.pg_concurrent


def test_migration_0012_backfills_existing_groups_and_downgrades_cleanly(
    require_postgres: str,
) -> None:
    """Migration 0012 tạo sẵn hội thoại cho nhóm đã có và hạ cấp về 0011 không lỗi."""
    cfg = get_alembic_config(require_postgres)
    engine = create_engine(require_postgres)
    try:
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "0011_groups_and_shares")

        owner_id = str(uuid.uuid4())
        group_id = str(uuid.uuid4())
        with Session(engine) as s:
            s.add(
                User(
                    id=owner_id,
                    email=f"m12-{uuid.uuid4().hex[:6]}@example.com",
                    display_name="Owner 0012",
                    password_hash="x",
                )
            )
            s.flush()
            s.add(Group(id=group_id, name="Nhóm có trước 0012", owner_id=owner_id))
            s.flush()
            s.add(GroupMember(group_id=group_id, user_id=owner_id))
            s.commit()

        command.upgrade(cfg, "0012_conversations_and_messages")
        with Session(engine) as s:
            conv = s.scalar(select(Conversation).where(Conversation.group_id == group_id))
            assert conv is not None
            assert conv.last_seq == 0

        command.downgrade(cfg, "0011_groups_and_shares")
        tables = set(inspect(engine).get_table_names())
        assert not ({"conversations", "messages", "conversation_reads"} & tables)
        with Session(engine) as s:
            assert s.get(Group, group_id) is not None

        command.upgrade(cfg, "head")
    finally:
        command.downgrade(cfg, "base")
        engine.dispose()
