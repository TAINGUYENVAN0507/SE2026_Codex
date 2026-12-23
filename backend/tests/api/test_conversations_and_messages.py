"""Kiểm thử API hội thoại và gửi/đọc tin nhắn theo thứ tự, chống gửi trùng (BE-21)."""

import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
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
    self_open = client.post("/api/v1/conversations", json={"email": lan.email})
    assert self_open.status_code == 422
    assert self_open.json()["error"]["code"] == "CANNOT_TARGET_SELF"

    missing = client.post("/api/v1/conversations", json={"email": "none@example.com"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "USER_NOT_FOUND"

    opened = client.post("/api/v1/conversations", json={"email": minh.email.upper()})
    assert opened.status_code == 201
    conv_id = opened.json()["id"]
    assert opened.json()["kind"] == "direct"
    assert opened.json()["title"] == "Minh"

    reopened = client.post("/api/v1/conversations", json={"email": minh.email})
    assert reopened.status_code == 200
    assert reopened.json()["id"] == conv_id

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

    _auth(client, minh)
    convs = client.get("/api/v1/conversations").json()["items"]
    assert convs[0]["unread_count"] == 3
    assert client.put(f"/api/v1/conversations/{conv_id}/read", json={"seq": 2}).status_code == 204
    assert client.get("/api/v1/conversations").json()["items"][0]["unread_count"] == 1
    assert client.put(f"/api/v1/conversations/{conv_id}/read", json={"seq": 1}).status_code == 204
    assert client.get("/api/v1/conversations").json()["items"][0]["unread_count"] == 1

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
