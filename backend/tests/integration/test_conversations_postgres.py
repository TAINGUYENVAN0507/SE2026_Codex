"""Kiểm thử đồng thời, migration 0012 và xóa dữ liệu chat trên PostgreSQL 16 thật (BE-21)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.security import create_access_token
from app.db.models.conversation import Conversation, ConversationRead, Message
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.services import conversations_service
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

    # Dùng 2 người gửi (10 tin mỗi người) để không vượt giới hạn 20 tin/tài khoản trong 60s.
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
                    # Quét chốt một vòng cuối sau khi tất cả sender đã hoàn tất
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

    # Client hỏi after nhận đủ đúng 20 tin, mỗi tin đúng một lần, theo thứ tự seq tăng dần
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

    # 1. Hai người cùng mở hội thoại với nhau một lúc -> đúng 1 hội thoại, 0 lỗi 500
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

    # 2. Hai request gửi cùng client_message_id một lúc -> đúng 1 tin, 0 lỗi 500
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


def test_meeting_card_share_failure_and_account_erasure_postgres(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lỗi chia sẻ khi gửi thẻ không lưu tin; xóa tài khoản mất tin & chat 2 người, giữ nhóm."""
    departing = _create_user(db_session, "departing")
    survivor = _create_user(db_session, "survivor")
    meeting = Meeting(
        id=str(uuid.uuid4()),
        owner_id=departing.id,
        title="Cuộc họp thẻ PG",
        source="upload",
        status="ready",
    )
    db_session.add(meeting)
    db_session.commit()

    departing_id, survivor_id, survivor_email = departing.id, survivor.id, survivor.email
    meeting_id = meeting.id
    engine = db_session.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with _make_client(session_factory, departing_id) as c_dep:
        direct_conv = c_dep.post("/api/v1/conversations", json={"email": survivor_email}).json()[
            "id"
        ]
        group_id = c_dep.post("/api/v1/groups", json={"name": "Nhóm còn sống"}).json()["id"]
        assert (
            c_dep.post(
                f"/api/v1/groups/{group_id}/members", json={"email": survivor_email}
            ).status_code
            == 201
        )
        group_conv = next(
            c["id"]
            for c in c_dep.get("/api/v1/conversations").json()["items"]
            if c["group_id"] == group_id
        )

        # 1. Lỗi chia sẻ khi gửi thẻ cuộc họp -> rollback hoàn toàn, 0 tin nhắn được lưu
        def boom(*args, **kwargs):
            raise RuntimeError("Lỗi chia sẻ Postgres")

        with monkeypatch.context() as patch:
            patch.setattr(conversations_service, "ensure_share_in_tx", boom)
            fail_res = c_dep.post(
                f"/api/v1/conversations/{direct_conv}/messages",
                json={"client_message_id": str(uuid.uuid4()), "meeting_id": meeting_id},
            )
            assert fail_res.status_code == 500
        assert c_dep.get(f"/api/v1/conversations/{direct_conv}/messages").json()["items"] == []

        # 2. Gửi tin ở cả hội thoại 2 người lẫn hội thoại nhóm
        assert (
            c_dep.post(
                f"/api/v1/conversations/{direct_conv}/messages",
                json={"client_message_id": str(uuid.uuid4()), "body": "Tin riêng"},
            ).status_code
            == 201
        )
        assert (
            c_dep.post(
                f"/api/v1/conversations/{group_conv}/messages",
                json={"client_message_id": str(uuid.uuid4()), "body": "Tin nhóm của người sắp xóa"},
            ).status_code
            == 201
        )

    with _make_client(session_factory, survivor_id) as c_surv:
        assert (
            c_surv.post(
                f"/api/v1/conversations/{group_conv}/messages",
                json={"client_message_id": str(uuid.uuid4()), "body": "Tin nhóm ở lại"},
            ).status_code
            == 201
        )

    # 3. Xóa tài khoản departing -> mất sạch tin của departing & hội thoại 2 người; nhóm vẫn chạy
    with _make_client(session_factory, departing_id) as c_dep:
        assert c_dep.delete("/api/v1/auth/me").status_code == 204

    db_session.expire_all()
    assert db_session.scalar(select(Message).where(Message.sender_id == departing_id)) is None
    assert db_session.get(Conversation, direct_conv) is None
    assert (
        db_session.scalar(select(ConversationRead).where(ConversationRead.user_id == departing_id))
        is None
    )
    assert db_session.get(Conversation, group_conv) is not None

    with _make_client(session_factory, survivor_id) as c_surv:
        msgs = c_surv.get(f"/api/v1/conversations/{group_conv}/messages").json()["items"]
        assert [m["body"] for m in msgs] == ["Tin nhóm ở lại"]
        # Hội thoại nhóm vẫn gửi tin tiếp được bình thường
        new_msg = c_surv.post(
            f"/api/v1/conversations/{group_conv}/messages",
            json={"client_message_id": str(uuid.uuid4()), "body": "Tiếp tục trò chuyện"},
        )
        assert new_msg.status_code == 201
