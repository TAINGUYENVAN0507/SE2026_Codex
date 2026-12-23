"""PRIV-19: người ngoài hội thoại không đọc, không gửi, không đánh dấu được.

Tin nhắn cũng không được lộ ra log, và thẻ cuộc họp không lộ gì sau khi thu hồi.
"""

import io
import logging
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.core.logging import JSONLogFormatter
from tests.privacy.sharing_world import (
    TITLE,
    World,
    open_world,
    routes_with,
    waits_for_chat,
    waits_for_sharing,
)

USER_TEXT = "CANARY_TIN_NHAN_5e0c"
GROUP_NAME = "CANARY_TEN_NHOM_9d41"
C = "/conversations/{conversation_id}"
ROUTES = {("GET", f"{C}/messages"), ("POST", f"{C}/messages"), ("PUT", f"{C}/read")}
NOBODY = {"available": False, "id": None, "title": None, "meeting_date": None, "status": None}


def text(body: str) -> dict[str, str]:
    return {"client_message_id": str(uuid.uuid4()), "body": body}


def card(world: World) -> dict[str, str]:
    return {"client_message_id": str(uuid.uuid4()), "meeting_id": world.meeting}


class Chat:
    """owner nhắn riêng với direct và nhắn trong nhóm có member; mỗi nơi có một tin bí mật."""

    def __init__(self, world: World) -> None:
        world.share_with_everyone()
        self.world = world
        self.direct = self.open("owner", "direct")
        self.group = next(c["id"] for c in self.listed("member") if c["group_id"] == world.group)
        for conversation in (self.direct, self.group):
            self.send("owner", conversation, text(USER_TEXT))

    def open(self, who: str, other: str) -> str:
        return self.world.done(
            who, "POST", "/conversations", json={"email": self.world.email(other)}
        )["id"]

    def listed(self, who: str) -> list[dict[str, Any]]:
        return self.world.done(who, "GET", "/conversations")["items"]

    def read(self, who: str, conversation: str) -> list[dict[str, Any]]:
        return self.world.done(who, "GET", f"/conversations/{conversation}/messages")["items"]

    def send(self, who: str, conversation: str, message: dict[str, str]) -> dict[str, Any]:
        return self.world.done(who, "POST", f"/conversations/{conversation}/messages", json=message)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    with open_world(tmp_path) as opened:
        yield opened


def _requests(conversation: str) -> list[tuple[str, str, dict[str, Any] | None]]:
    base = f"/conversations/{conversation}"
    return [
        ("GET", f"{base}/messages", None),
        ("GET", f"{base}/messages?after=0", None),
        ("POST", f"{base}/messages", text("xen vào")),
        ("PUT", f"{base}/read", {"seq": 1}),
    ]


def test_priv19_every_conversation_route_is_covered() -> None:
    assert routes_with("conversation_id") == ROUTES
    assert {(method, path.split("?")[0]) for method, path, _ in _requests("{conversation_id}")} == {
        (method, path) for method, path in ROUTES
    }


@waits_for_chat
@pytest.mark.parametrize(
    ("place", "outsiders"),
    [
        ("direct", ("member", "left", "revoked", "stranger")),
        ("group", ("direct", "left", "revoked", "stranger")),
    ],
)
def test_priv19_outsiders_are_told_the_conversation_does_not_exist(
    world: World, place: str, outsiders: tuple[str, ...]
) -> None:
    chat = Chat(world)
    conversation = getattr(chat, place)
    before = chat.read("owner", conversation)
    for who in outsiders:
        for method, path, body in _requests(conversation):
            response = world.call(who, method, path, json=body)
            assert response.status_code == 404, (who, method, path)
            assert response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"
        assert conversation not in {c["id"] for c in chat.listed(who)}
    assert chat.read("owner", conversation) == before


@waits_for_chat
def test_priv19_nobody_chats_without_a_session(world: World) -> None:
    chat = Chat(world)
    for method, path, body in _requests(chat.direct):
        assert world.call(None, method, path, json=body).status_code == 401


@waits_for_chat
def test_priv19_leaving_the_group_closes_its_conversation(world: World) -> None:
    chat = Chat(world)
    assert USER_TEXT in [m["body"] for m in chat.read("member", chat.group)]
    world.done("member", "DELETE", f"/groups/{world.group}/members/{world.users['member']}")
    for method, path, body in _requests(chat.group):
        assert world.call("member", method, path, json=body).status_code == 404
    assert USER_TEXT not in str(chat.listed("member"))


@waits_for_chat
def test_priv19_only_the_owner_can_send_the_meeting_as_a_card(world: World) -> None:
    """Người xem gửi tiếp được thẻ thì chủ mất quyền quyết định ai được xem."""
    chat = Chat(world)
    between_viewers = chat.open("direct", "stranger")
    path = f"/conversations/{between_viewers}/messages"

    viewer = world.call("direct", "POST", path, json=card(world))
    assert (viewer.status_code, viewer.json()["error"]["code"]) == (403, "FORBIDDEN")
    outsider = world.call("stranger", "POST", path, json=card(world))
    assert (outsider.status_code, outsider.json()["error"]["code"]) == (404, "MEETING_NOT_FOUND")

    assert chat.read("direct", between_viewers) == []
    assert world.call("stranger", "GET", f"/meetings/{world.meeting}").status_code == 404


@waits_for_chat
def test_priv19_card_opens_the_meeting_only_for_that_conversation(world: World) -> None:
    chat = Chat(world)
    path = f"/meetings/{world.meeting}"
    conversation = chat.open("owner", "stranger")
    chat.send("owner", conversation, card(world))

    (message,) = chat.read("stranger", conversation)
    assert message["meeting"]["available"] is True
    assert message["meeting"]["title"] == TITLE
    assert world.call("stranger", "GET", path).status_code == 200
    assert world.call("left", "GET", path).status_code == 404


@waits_for_chat
@pytest.mark.parametrize("how", ["revoke", "delete"])
def test_priv19_card_shows_nothing_once_access_is_gone(world: World, how: str) -> None:
    chat = Chat(world)
    conversation = chat.open("owner", "stranger")
    chat.send("owner", conversation, card(world))

    path = f"/meetings/{world.meeting}"
    if how == "delete":
        world.done("owner", "DELETE", path)
    else:
        shares = world.done("owner", "GET", f"{path}/shares")["items"]
        share = next(s for s in shares if s["user"] and s["user"]["id"] == world.users["stranger"])
        world.done("owner", "DELETE", f"{path}/shares/{share['id']}")

    (message,) = chat.read("stranger", conversation)
    assert message["meeting"] == NOBODY
    for url in (f"/conversations/{conversation}/messages", "/conversations"):
        response = world.call("stranger", "GET", url)
        assert TITLE not in response.text
        assert world.meeting not in response.text


@waits_for_chat
def test_priv19_deleted_account_leaves_no_message_behind(world: World) -> None:
    chat = Chat(world)
    chat.send("direct", chat.direct, text("tin của người sắp xóa tài khoản"))
    chat.send("member", chat.group, text("tin nhóm của người sắp xóa tài khoản"))
    for who in ("direct", "member"):
        world.done(who, "DELETE", "/auth/me")
        for method, path, body in _requests(chat.group):
            assert world.call(who, method, path, json=body).status_code == 401

    assert [m["body"] for m in chat.read("owner", chat.group)] == [USER_TEXT]
    assert chat.direct not in {c["id"] for c in chat.listed("owner")}


@pytest.fixture
def log() -> Iterator[io.StringIO]:
    """Log đúng định dạng chạy thật, ở mức chi tiết nhất."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JSONLogFormatter())
    root = logging.getLogger()
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        root.setLevel(level)


def _broken_commit(self: Session) -> None:
    raise RuntimeError(f"{USER_TEXT} {GROUP_NAME} owner@example.com")


@waits_for_sharing
def test_priv19_group_name_and_email_stay_out_of_the_log(
    world: World, log: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.share_with_everyone()
    group = f"/groups/{world.group}"
    world.done("owner", "PATCH", group, json={"name": GROUP_NAME})
    members = f"{group}/members"
    assert world.call("owner", "POST", members, json={"email": "la@example.com"}).status_code == 404
    too_long = world.call("owner", "PATCH", group, json={"name": GROUP_NAME * 10})
    assert too_long.status_code == 422
    monkeypatch.setattr(Session, "commit", _broken_commit)
    _expect_500(world, "PATCH", group, {"name": GROUP_NAME})
    _assert_clean(log)


@waits_for_chat
def test_priv19_message_text_stays_out_of_the_log(
    world: World, log: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = Chat(world)
    path = f"/conversations/{chat.direct}/messages"
    chat.read("direct", chat.direct)
    assert world.call("owner", "POST", path, json=text(USER_TEXT * 200)).status_code == 422
    assert world.call("stranger", "POST", path, json=text(USER_TEXT)).status_code == 404
    monkeypatch.setattr(Session, "commit", _broken_commit)
    _expect_500(world, "POST", path, text(USER_TEXT))
    _assert_clean(log)


def _expect_500(world: World, method: str, path: str, body: dict[str, Any]) -> None:
    """Lỗi bất ngờ có dữ liệu người dùng trong message; log chỉ được ghi loại lỗi."""
    world.client._transport.raise_server_exceptions = False
    response = world.call("owner", method, path, json=body)
    assert response.status_code == 500
    assert USER_TEXT not in response.text


def _assert_clean(log: io.StringIO) -> None:
    written = log.getvalue()
    assert '"path"' in written, "Log truy cập không được ghi nên test không chứng minh được gì"
    for secret in (USER_TEXT, GROUP_NAME, "@example.com"):
        assert secret not in written
