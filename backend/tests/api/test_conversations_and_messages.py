"""Kiểm thử API hội thoại, tin nhắn, thẻ cuộc họp, ngân sách truy vấn và rate limit (BE-21)."""

import logging
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.conversation import Conversation, Message
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.services import conversations_service
from app.services.storage import LocalStorage, get_storage


@pytest.fixture
def test_db() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(base_dir=tmp_path)


@pytest.fixture
def client(test_db: Session, storage: LocalStorage) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield test_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _user(db: Session, name: str, email: str | None = None) -> User:
    u = User(
        id=str(uuid.uuid4()),
        email=email or f"u-{uuid.uuid4().hex[:8]}@example.com",
        display_name=name,
        password_hash="x",
    )
    db.add(u)
    db.commit()
    return u


def _meeting(db: Session, owner: User, title: str = "Họp dự án") -> Meeting:
    m = Meeting(
        id=str(uuid.uuid4()),
        owner_id=owner.id,
        title=title,
        source="upload",
        status="ready",
        meeting_date="2026-12-23",
    )
    db.add(m)
    db.commit()
    return m


def _auth(client: TestClient, user: User) -> None:
    client.cookies.set("session_token", create_access_token(user.id))


def test_direct_and_group_chat_pagination_read_watermark_and_new_member_unread(
    client: TestClient, test_db: Session
) -> None:
    """Mở hội thoại, phân trang after/before, mốc đọc không lùi và thành viên mới unread=0."""
    lan = _user(test_db, "Lan")
    minh = _user(test_db, "Minh")
    hoa = _user(test_db, "Hoa")

    _auth(client, lan)
    # Lỗi mở hội thoại với chính mình / email chưa đăng ký
    self_open = client.post("/api/v1/conversations", json={"email": lan.email})
    assert self_open.status_code == 422
    assert self_open.json()["error"]["code"] == "CANNOT_TARGET_SELF"

    missing = client.post("/api/v1/conversations", json={"email": "none@example.com"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "USER_NOT_FOUND"

    # Mở hội thoại 2 người: lần đầu 201, lần sau 200 cùng ID
    opened = client.post("/api/v1/conversations", json={"email": minh.email.upper()})
    assert opened.status_code == 201
    conv_id = opened.json()["id"]
    assert opened.json()["kind"] == "direct"
    assert opened.json()["title"] == "Minh"

    reopened = client.post("/api/v1/conversations", json={"email": minh.email})
    assert reopened.status_code == 200
    assert reopened.json()["id"] == conv_id

    # Gửi 3 tin và thử gửi lại client_message_id của tin 2 -> 200 không sinh tin mới
    cid2 = str(uuid.uuid4())
    for idx, cid in enumerate((str(uuid.uuid4()), cid2, str(uuid.uuid4())), start=1):
        res = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"client_message_id": cid, "body": f"Tin {idx}"},
        )
        assert res.status_code == 201
        assert res.json()["seq"] == idx

    dup = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"client_message_id": cid2, "body": "Tin 2 lặp"},
    )
    assert dup.status_code == 200
    assert dup.json()["seq"] == 2
    assert dup.json()["body"] == "Tin 2"

    # Phân trang after / before / gửi cả hai bị 422
    both = client.get(f"/api/v1/conversations/{conv_id}/messages?after=1&before=3")
    assert both.status_code == 422
    assert [
        m["seq"]
        for m in client.get(f"/api/v1/conversations/{conv_id}/messages?after=1").json()["items"]
    ] == [2, 3]
    assert [
        m["seq"]
        for m in client.get(f"/api/v1/conversations/{conv_id}/messages?before=3&limit=1").json()[
            "items"
        ]
    ] == [2]

    # Minh có 3 tin chưa đọc; đánh dấu seq=2 -> còn 1; đánh dấu lùi seq=1 -> vẫn còn 1
    _auth(client, minh)
    convs = client.get("/api/v1/conversations").json()["items"]
    assert convs[0]["unread_count"] == 3
    assert client.put(f"/api/v1/conversations/{conv_id}/read", json={"seq": 2}).status_code == 204
    assert client.get("/api/v1/conversations").json()["items"][0]["unread_count"] == 1
    assert client.put(f"/api/v1/conversations/{conv_id}/read", json={"seq": 1}).status_code == 204
    assert client.get("/api/v1/conversations").json()["items"][0]["unread_count"] == 1

    # Nhóm: gửi tin trước khi Hoa vào -> Hoa vào sau có unread_count = 0
    _auth(client, lan)
    group_id = client.post("/api/v1/groups", json={"name": "Nhóm chat"}).json()["id"]
    group_conv_id = next(
        c["id"]
        for c in client.get("/api/v1/conversations").json()["items"]
        if c["group_id"] == group_id
    )
    assert (
        client.post(
            f"/api/v1/conversations/{group_conv_id}/messages",
            json={"client_message_id": str(uuid.uuid4()), "body": "Tin cũ trước khi Hoa vào"},
        ).status_code
        == 201
    )
    assert (
        client.post(f"/api/v1/groups/{group_id}/members", json={"email": hoa.email}).status_code
        == 201
    )
    _auth(client, hoa)
    hoa_group_conv = next(
        c for c in client.get("/api/v1/conversations").json()["items"] if c["id"] == group_conv_id
    )
    assert hoa_group_conv["unread_count"] == 0


def test_meeting_card_rolls_back_atomically_when_share_step_fails(
    client: TestClient, test_db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nếu bước tạo lượt chia sẻ lỗi khi gửi thẻ cuộc họp thì không có tin nào được lưu."""
    lan = _user(test_db, "Lan")
    minh = _user(test_db, "Minh")
    meeting = _meeting(test_db, lan, "Họp bí mật")

    _auth(client, lan)
    conv_id = client.post("/api/v1/conversations", json={"email": minh.email}).json()["id"]

    def fail_share(*args, **kwargs):
        raise RuntimeError("Mô phỏng lỗi tạo lượt chia sẻ")

    monkeypatch.setattr(conversations_service, "ensure_share_in_tx", fail_share)
    client._transport.raise_server_exceptions = False
    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"client_message_id": str(uuid.uuid4()), "meeting_id": meeting.id},
    )
    assert res.status_code == 500

    # Không có tin nhắn nào được lưu và last_seq vẫn là 0
    assert client.get(f"/api/v1/conversations/{conv_id}/messages").json()["items"] == []
    conv = test_db.get(Conversation, conv_id)
    assert conv is not None and conv.last_seq == 0


def test_get_messages_query_count_is_constant_from_1_to_50_meeting_cards(
    client: TestClient, test_db: Session
) -> None:
    """GET /messages có số truy vấn không đổi khi tăng từ 1 lên 50 tin có thẻ cuộc họp."""
    lan = _user(test_db, "Lan")
    minh = _user(test_db, "Minh")
    _auth(client, lan)
    conv_id = client.post("/api/v1/conversations", json={"email": minh.email}).json()["id"]

    def seed_card(seq: int) -> None:
        m = Meeting(
            id=str(uuid.uuid4()),
            owner_id=lan.id,
            title=f"Cuộc họp thẻ {seq}",
            source="upload",
            status="ready",
            meeting_date="2026-12-23",
        )
        test_db.add(m)
        test_db.flush()
        test_db.add(MeetingShare(meeting_id=m.id, user_id=minh.id))
        test_db.add(
            Message(
                id=str(uuid.uuid4()),
                conversation_id=conv_id,
                seq=seq,
                sender_id=lan.id,
                kind="meeting",
                body=None,
                meeting_id=m.id,
                client_message_id=str(uuid.uuid4()),
            )
        )

    seed_card(1)
    conv = test_db.get(Conversation, conv_id)
    assert conv is not None
    conv.last_seq = 1
    test_db.commit()

    _auth(client, minh)
    queries: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    engine = test_db.bind
    assert engine is not None
    event.listen(engine, "before_cursor_execute", capture)
    try:
        queries.clear()
        res_1 = client.get(f"/api/v1/conversations/{conv_id}/messages?limit=50")
        assert res_1.status_code == 200
        assert len(res_1.json()["items"]) == 1
        assert res_1.json()["items"][0]["meeting"]["available"] is True
        count_1 = len(queries)

        for seq in range(2, 51):
            seed_card(seq)
        conv.last_seq = 50
        test_db.commit()

        queries.clear()
        res_50 = client.get(f"/api/v1/conversations/{conv_id}/messages?limit=50")
        assert res_50.status_code == 200
        assert len(res_50.json()["items"]) == 50
        assert all(item["meeting"]["available"] is True for item in res_50.json()["items"])
        count_50 = len(queries)
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert count_50 == count_1 <= 4, (
        f"Phát hiện N+1 trên GET /messages: 1 thẻ={count_1}, 50 thẻ={count_50}"
    )


def test_rate_limit_with_fake_clock_ignores_duplicate_client_message_id(
    client: TestClient,
    test_db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Quá 20 tin trong 60s trả 429 RATE_LIMITED kèm Retry-After; gửi lại tin cũ không bị tính."""
    lan = _user(test_db, "Lan")
    minh = _user(test_db, "Minh")
    _auth(client, lan)
    conv_id = client.post("/api/v1/conversations", json={"email": minh.email}).json()["id"]

    clock = [datetime(2026, 12, 23, 10, 0, 0, tzinfo=UTC)]
    monkeypatch.setattr(conversations_service, "utc_now", lambda: clock[0])

    canary_msg = "CANARY_RATE_MSG_8b2d"
    sent_ids: list[str] = []

    with caplog.at_level(logging.INFO):
        for idx in range(conversations_service.MESSAGE_RATE_LIMIT_MAX):
            cid = str(uuid.uuid4())
            sent_ids.append(cid)
            res = client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"client_message_id": cid, "body": f"{canary_msg} #{idx}"},
            )
            assert res.status_code == 201, res.text

        # Tiến 10 giây -> tin thứ 21 phải nhận 429 RATE_LIMITED với Retry-After: 50
        clock[0] = clock[0] + timedelta(seconds=10)
        blocked = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"client_message_id": str(uuid.uuid4()), "body": f"{canary_msg} blocked"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"
        assert blocked.headers.get("Retry-After") == "50"

        # Gửi lại đúng client_message_id của tin đầu tiên -> 200 OK, không bị tính rate limit
        replayed = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"client_message_id": sent_ids[0], "body": f"{canary_msg} #0"},
        )
        assert replayed.status_code == 200
        assert replayed.json()["seq"] == 1

        # Tiến tới đúng mốc +60 giây từ tin đầu -> gửi mới lại thành công
        clock[0] = datetime(2026, 12, 23, 10, 1, 0, tzinfo=UTC)
        unblocked = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"client_message_id": str(uuid.uuid4()), "body": f"{canary_msg} ok"},
        )
        assert unblocked.status_code == 201
        assert unblocked.json()["seq"] == 21

    assert canary_msg not in caplog.text
    assert (
        len(list(test_db.scalars(select(Message).where(Message.conversation_id == conv_id)))) == 21
    )
