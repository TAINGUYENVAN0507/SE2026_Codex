"""Kiểm thử đồng thời và migration 0012 của chat trên PostgreSQL 16 thật (BE-21)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.security import create_access_token
from app.db.models.conversation import Conversation, Message
from app.db.models.group import Group, GroupMember
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from tests.conftest import get_alembic_config

pytestmark = pytest.mark.pg_concurrent


def _create_user(db: Session, prefix: str) -> User:
    u = User(
        id=str(uuid.uuid4()),
        email=f"{prefix}-{uuid.uuid4().hex[:8]}@example.com",
        display_name=prefix,
        password_hash="x",
    )
    db.add(u)
    db.flush()
    return u


def _make_client(session_factory: sessionmaker, user_id: str) -> TestClient:
    app = create_app()

    def _override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(
        app,
        cookies={"session_token": create_access_token(user_id)},
        raise_server_exceptions=False,
    )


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


def test_twenty_concurrent_sends_and_continuous_after_polling_postgres(
    db_session: Session,
) -> None:
    """20 lượt gửi song song sinh seq 1..20 liên tục; client hỏi after nhận đủ 20 tin đúng 1 lần."""
    lan = _create_user(db_session, "lan")
    minh = _create_user(db_session, "minh")
    group = Group(id=str(uuid.uuid4()), name="Nhóm song song", owner_id=lan.id)
    db_session.add(group)
    db_session.flush()
    db_session.add_all(
        [
            GroupMember(group_id=group.id, user_id=lan.id),
            GroupMember(group_id=group.id, user_id=minh.id),
        ]
    )
    conv = Conversation(id=str(uuid.uuid4()), group_id=group.id, last_seq=0)
    db_session.add(conv)
    db_session.commit()

    lan_id, minh_id, conv_id = lan.id, minh.id, conv.id
    engine = db_session.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    senders = [lan_id if i % 2 == 0 else minh_id for i in range(20)]
    start_barrier = Barrier(21)
    sending_done = Event()
    polled_messages: list[dict] = []

    def send_one(idx: int) -> tuple[int, int]:
        with _make_client(session_factory, senders[idx]) as c:
            start_barrier.wait(timeout=15)
            res = c.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"client_message_id": str(uuid.uuid4()), "body": f"Tin song song {idx}"},
            )
            seq = res.json()["seq"] if res.status_code == 201 else -1
            return res.status_code, seq

    def poll_after() -> list[dict]:
        seen_seq = 0
        collected: list[dict] = []
        with _make_client(session_factory, minh_id) as c:
            start_barrier.wait(timeout=15)
            while True:
                res = c.get(f"/api/v1/conversations/{conv_id}/messages?after={seen_seq}&limit=50")
                assert res.status_code == 200, res.text
                batch = res.json()["items"]
                if batch:
                    collected.extend(batch)
                    seen_seq = batch[-1]["seq"]
                if sending_done.is_set() and len(collected) >= 20:
                    break
                if sending_done.is_set() and not batch:
                    final_res = c.get(
                        f"/api/v1/conversations/{conv_id}/messages?after={seen_seq}&limit=50"
                    )
                    collected.extend(final_res.json()["items"])
                    break
        return collected

    with ThreadPoolExecutor(max_workers=21) as pool:
        poll_future = pool.submit(poll_after)
        send_futures = [pool.submit(send_one, i) for i in range(20)]
        send_results = [f.result(timeout=30) for f in send_futures]
        sending_done.set()
        polled_messages = poll_future.result(timeout=30)

    assert all(code == 201 for code, _ in send_results), send_results
    sent_seqs = sorted(seq for _, seq in send_results)
    assert sent_seqs == list(range(1, 21))

    polled_ids = [m["id"] for m in polled_messages]
    polled_seqs = [m["seq"] for m in polled_messages]
    assert len(polled_messages) == 20
    assert len(set(polled_ids)) == 20
    assert polled_seqs == list(range(1, 21))


def test_concurrent_duplicate_client_message_id_and_open_conversation_postgres(
    db_session: Session,
) -> None:
    """Mở hội thoại song song -> 1 hội thoại; gửi trùng client_message_id song song -> 1 tin."""
    lan = _create_user(db_session, "lan-dup")
    minh = _create_user(db_session, "minh-dup")
    db_session.commit()

    lan_id, lan_email = lan.id, lan.email
    minh_id, minh_email = minh.id, minh.email
    engine = db_session.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    open_barrier = Barrier(2)

    def open_pair(actor_id: str, other_email: str) -> tuple[int, str]:
        with _make_client(session_factory, actor_id) as c:
            open_barrier.wait(timeout=10)
            res = c.post("/api/v1/conversations", json={"email": other_email})
            cid = res.json()["id"] if res.status_code in (200, 201) else res.text
            return res.status_code, cid

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(open_pair, lan_id, minh_email)
        f2 = pool.submit(open_pair, minh_id, lan_email)
        open_results = [f1.result(timeout=15), f2.result(timeout=15)]

    assert sorted(code for code, _ in open_results) == [200, 201], open_results
    conv_ids = {cid for _, cid in open_results}
    assert len(conv_ids) == 1
    conv_id = conv_ids.pop()

    same_client_id = str(uuid.uuid4())
    msg_barrier = Barrier(2)

    def send_dup() -> tuple[int, str]:
        with _make_client(session_factory, lan_id) as c:
            msg_barrier.wait(timeout=10)
            res = c.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"client_message_id": same_client_id, "body": "Tin gửi hai lần"},
            )
            mid = res.json()["id"] if res.status_code in (200, 201) else res.text
            return res.status_code, mid

    with ThreadPoolExecutor(max_workers=2) as pool:
        m1 = pool.submit(send_dup)
        m2 = pool.submit(send_dup)
        msg_results = [m1.result(timeout=15), m2.result(timeout=15)]

    assert sorted(code for code, _ in msg_results) == [200, 201], msg_results
    assert len({mid for _, mid in msg_results}) == 1
    db_session.expire_all()
    assert (
        db_session.scalar(
            select(func.count()).select_from(Message).where(Message.conversation_id == conv_id)
        )
        == 1
    )
