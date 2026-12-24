"""Gửi thẻ cuộc họp trùng lúc với đổi thành viên, xóa nhóm, xóa tài khoản (BE-21, PRIV-19)."""

import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.conversation import Conversation
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.services import conversations_service
from app.services.erasure.service import erase_user
from app.services.storage import get_storage
from tests.integration.test_conversations_postgres import _create_user, _make_client

pytestmark = pytest.mark.pg_concurrent

API = "/api/v1"


class World:
    """Lan là chủ nhóm, Minh là thành viên có một cuộc họp, Hoa ở ngoài nhóm."""

    def __init__(self, db: Session) -> None:
        lan, minh, hoa = (_create_user(db, name) for name in ("lan", "minh", "hoa"))
        group = Group(id=str(uuid.uuid4()), name="Nhóm", owner_id=lan.id)
        db.add(group)
        db.flush()
        db.add_all([GroupMember(group_id=group.id, user_id=u.id) for u in (lan, minh)])
        low, high = sorted([minh.id, hoa.id])
        in_group = Conversation(id=str(uuid.uuid4()), group_id=group.id, last_seq=0)
        direct = Conversation(id=str(uuid.uuid4()), user_a_id=low, user_b_id=high, last_seq=0)
        meeting = Meeting(id=str(uuid.uuid4()), owner_id=minh.id, title="Họp", status="ready")
        db.add_all([in_group, direct, meeting])
        db.commit()
        self.lan, self.minh, self.hoa, self.hoa_email = lan.id, minh.id, hoa.id, hoa.email
        self.group, self.meeting = group.id, meeting.id
        self.in_group, self.direct = in_group.id, direct.id
        db.rollback()
        self.sessions = sessionmaker(autoflush=False, bind=db.get_bind())

    def call(self, user_id: str, method: str, path: str, body: dict | None = None):
        with _make_client(self.sessions, user_id) as client:
            return client.request(method, API + path, json=body)

    def send(self, conversation_id: str, **content: str) -> int:
        body = {"client_message_id": str(uuid.uuid4()), **content}
        path = f"/conversations/{conversation_id}/messages"
        return self.call(self.minh, "POST", path, body).status_code


@pytest.fixture
def world(db_session: Session) -> World:
    return World(db_session)


def _race(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    conversation_id: str,
    other: Callable[[], object],
) -> tuple[int, object]:
    """Dừng lượt gửi thẻ ngay trước bước chia sẻ, cho `other` chen vào rồi chạy tiếp."""
    inside, resume = Event(), Event()
    real_share = conversations_service.ensure_share_in_tx

    def paused_share(*args, **kwargs):
        inside.set()
        resume.wait(5)
        return real_share(*args, **kwargs)

    monkeypatch.setattr(conversations_service, "ensure_share_in_tx", paused_share)
    with ThreadPoolExecutor(2) as pool:
        sending = pool.submit(world.send, conversation_id, meeting_id=world.meeting)
        assert inside.wait(5)
        competing = pool.submit(other)
        time.sleep(0.8)
        resume.set()
        return sending.result(20), competing.result(20)


def test_delete_group_while_sending_a_card(world: World, monkeypatch) -> None:
    sent, deleted = _race(
        world,
        monkeypatch,
        world.in_group,
        lambda: world.call(world.lan, "DELETE", f"/groups/{world.group}").status_code,
    )
    assert (sent, deleted) == (201, 204)


def test_add_member_while_sending_a_card(world: World, monkeypatch) -> None:
    path, body = f"/groups/{world.group}/members", {"email": world.hoa_email}
    sent, added = _race(
        world,
        monkeypatch,
        world.in_group,
        lambda: world.call(world.lan, "POST", path, body).status_code,
    )
    assert (sent, added) == (201, 201)


def test_removed_member_leaves_no_share_behind(world: World, monkeypatch) -> None:
    path = f"/groups/{world.group}/members/{world.minh}"
    _race(
        world,
        monkeypatch,
        world.in_group,
        lambda: world.call(world.lan, "DELETE", path).status_code,
    )
    with world.sessions() as db:
        assert db.get(GroupMember, (world.group, world.minh)) is None
        assert db.scalars(select(MeetingShare)).all() == []
    assert world.call(world.lan, "GET", f"/meetings/{world.meeting}").status_code == 404


def test_receiver_erased_while_sending_a_card(world: World, monkeypatch) -> None:
    def erase() -> str:
        with world.sessions() as db:
            erase_user(db, get_storage(), world.hoa)
        return "erased"

    sent, erased = _race(world, monkeypatch, world.direct, erase)
    assert (sent, erased) == (201, "erased")


def test_read_marker_never_passes_the_last_message(world: World) -> None:
    path = f"/conversations/{world.in_group}"
    for seq in (10**6, 2**31):
        assert world.call(world.lan, "PUT", f"{path}/read", {"seq": seq}).status_code == 204
    assert world.send(world.in_group, body="Tin mới") == 201
    items = world.call(world.lan, "GET", "/conversations").json()["items"]
    assert [item["unread_count"] for item in items] == [1]


def test_huge_cursor_is_not_a_server_error(world: World) -> None:
    path = f"/conversations/{world.in_group}/messages"
    for name in ("after", "before"):
        assert world.call(world.lan, "GET", f"{path}?{name}={2**70}").status_code == 200
