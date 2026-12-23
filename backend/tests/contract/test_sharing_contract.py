"""Hợp đồng API của nhóm, chia sẻ cuộc họp và chat (SH-06)."""

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.schemas.conversation import (
    ConversationCreate,
    ConversationListOut,
    MessageCreate,
    MessageListOut,
)
from app.schemas.group import GroupDetailOut, GroupListOut, GroupMemberAdd, GroupWrite
from app.schemas.meeting import MeetingListOut
from app.schemas.share import ShareCreate, ShareListOut

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "api"
ID = str(uuid.uuid4())
OTHER_ID = str(uuid.uuid4())

ROUTES = [
    ("GET", "/groups", "/groups"),
    ("POST", "/groups", "/groups"),
    ("GET", "/groups/{group_id}", f"/groups/{ID}"),
    ("PATCH", "/groups/{group_id}", f"/groups/{ID}"),
    ("DELETE", "/groups/{group_id}", f"/groups/{ID}"),
    ("POST", "/groups/{group_id}/members", f"/groups/{ID}/members"),
    ("DELETE", "/groups/{group_id}/members/{user_id}", f"/groups/{ID}/members/{OTHER_ID}"),
    ("GET", "/meetings/{meeting_id}/shares", f"/meetings/{ID}/shares"),
    ("POST", "/meetings/{meeting_id}/shares", f"/meetings/{ID}/shares"),
    ("DELETE", "/meetings/{meeting_id}/shares/{share_id}", f"/meetings/{ID}/shares/{OTHER_ID}"),
    ("GET", "/conversations", "/conversations"),
    ("POST", "/conversations", "/conversations"),
    ("GET", "/conversations/{conversation_id}/messages", f"/conversations/{ID}/messages"),
    ("POST", "/conversations/{conversation_id}/messages", f"/conversations/{ID}/messages"),
    ("PUT", "/conversations/{conversation_id}/read", f"/conversations/{ID}/read"),
]


@pytest.mark.parametrize(("method", "path", "url"), ROUTES)
def test_sh06_route_is_published_and_needs_a_session(method: str, path: str, url: str) -> None:
    app = create_app()
    operation = app.openapi()["paths"][f"/api/v1{path}"][method.lower()]
    assert "401" in operation["responses"]

    with TestClient(app) as client:
        response = client.request(method, f"/api/v1{url}")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_sh06_email_is_never_a_path_or_query_parameter() -> None:
    """URL nằm trong lịch sử trình duyệt và log của proxy nên không được chứa email."""
    for path, operations in create_app().openapi()["paths"].items():
        for operation in operations.values():
            names = {p["name"] for p in operation.get("parameters", [])}
            assert not names & {"email", "body", "name"}, path


def test_sh06_meeting_list_defaults_to_owned() -> None:
    parameters = create_app().openapi()["paths"]["/api/v1/meetings"]["get"]["parameters"]
    scope = next(p for p in parameters if p["name"] == "scope")
    assert scope["required"] is False
    assert scope["schema"]["default"] == "owned"
    assert scope["schema"]["enum"] == ["owned", "shared"]


@pytest.mark.parametrize(
    ("name", "schema"),
    [
        ("group_list", GroupListOut),
        ("group_detail", GroupDetailOut),
        ("meeting_shares", ShareListOut),
        ("meeting_list_shared", MeetingListOut),
        ("conversation_list", ConversationListOut),
        ("conversation_messages", MessageListOut),
    ],
)
def test_sh06_fixture_has_every_field_of_its_schema(name: str, schema) -> None:
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    parsed = schema.model_validate(data)
    assert parsed.model_dump(mode="json").keys() == data.keys()
    for item, raw in zip(getattr(parsed, "items", []), data.get("items", []), strict=True):
        assert item.model_dump(mode="json").keys() == raw.keys()


def test_sh06_fixtures_cover_both_sides_of_each_choice() -> None:
    def items(name: str) -> list[dict]:
        return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["items"]

    assert {s["kind"] for s in items("meeting_shares")} == {"group", "user"}
    assert {c["kind"] for c in items("conversation_list")} == {"group", "direct"}
    assert {m["access"] for m in items("meeting_list_shared")} == {"viewer"}
    cards = [m["meeting"] for m in items("conversation_messages") if m["kind"] == "meeting"]
    assert {c["available"] for c in cards} == {True, False}
    revoked = next(c for c in cards if not c["available"])
    assert [k for k, v in revoked.items() if v is not None] == ["available"]


@pytest.mark.parametrize("payload", [{}, {"group_id": ID, "email": "lan@example.com"}])
def test_sh06_share_needs_exactly_one_target(payload: dict) -> None:
    with pytest.raises(ValidationError):
        ShareCreate.model_validate(payload)


@pytest.mark.parametrize(
    "content",
    [{}, {"body": "chào", "meeting_id": ID}, {"body": "  \n "}, {"body": "a" * 2001}],
    ids=["nothing", "both", "blank", "too-long"],
)
def test_sh06_message_rejects_invalid_content(content: dict) -> None:
    with pytest.raises(ValidationError):
        MessageCreate.model_validate({"client_message_id": ID, **content})


def test_sh06_message_keeps_line_breaks_and_accepts_the_longest_body() -> None:
    message = MessageCreate.model_validate({"client_message_id": ID, "body": " dòng 1\ndòng 2 "})
    assert message.body == "dòng 1\ndòng 2"
    longest = MessageCreate.model_validate({"client_message_id": ID, "body": "ắ" * 2000})
    assert len(longest.body or "") == 2000


@pytest.mark.parametrize("schema", [GroupMemberAdd, ShareCreate, ConversationCreate])
def test_sh06_email_is_normalized_like_sign_up(schema) -> None:
    assert schema.model_validate({"email": " Lan@Example.COM "}).email == "lan@example.com"


@pytest.mark.parametrize(
    ("schema", "payload"),
    [
        (GroupWrite, {"name": "nhóm\x00A"}),
        (GroupMemberAdd, {"email": "lan\x00@example.com"}),
        (MessageCreate, {"client_message_id": ID, "body": "chào\x00"}),
    ],
)
def test_sh06_nul_is_rejected_because_postgres_cannot_store_it(schema, payload: dict) -> None:
    with pytest.raises(ValidationError):
        schema.model_validate(payload)


def test_sh06_new_error_codes_are_in_the_catalogue() -> None:
    catalogue = (FIXTURES.parents[1] / "error_codes.md").read_text(encoding="utf-8")
    for code in (
        "GROUP_NOT_FOUND",
        "USER_NOT_FOUND",
        "SHARE_NOT_FOUND",
        "CONVERSATION_NOT_FOUND",
        "ALREADY_GROUP_MEMBER",
        "GROUP_FULL",
        "CANNOT_TARGET_SELF",
        "RATE_LIMITED",
    ):
        assert f"| `{code}` |" in catalogue
