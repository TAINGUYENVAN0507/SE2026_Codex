"""PRIV-18: mỗi API cuộc họp trả đúng kết quả cho từng vai.

Thêm API cuộc họp mới mà chưa khai vai trong bảng `ENDPOINTS` thì test đỏ.
"""

import io
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pytest
from pypdf import PdfReader

from tests.privacy.sharing_world import (
    NEEDS_SHARING,
    OUTSIDERS,
    REMOVED,
    SHARING_PENDING,
    TITLE,
    VIEWERS,
    World,
    open_world,
    routes_with,
    waits_for_sharing,
)

Kind = Literal["read", "owner"]


@dataclass(frozen=True)
class Endpoint:
    """`read`: chủ và người xem dùng được. `owner`: chỉ chủ, người xem nhận 403."""

    method: str
    path: str
    kind: Kind
    ok: int = 200
    query: str = ""
    json: Callable[[World], dict[str, Any]] | None = None
    needs_sharing_api: bool = False
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return f"{self.method} {self.path}{self.query}"

    def url(self, world: World, meeting: str | None = None) -> str:
        return (
            self.path.format(
                meeting_id=meeting or world.meeting,
                job_id=world.job,
                segment_id=world.segment,
                speaker_id=world.speaker,
                item_id=world.item,
                share_id=world.share,
            )
            + self.query
        )

    def send(self, world: World, who: str | None, meeting: str | None = None):
        body = self.json(world) if self.json else None
        return world.call(
            who, self.method, self.url(world, meeting), json=body, headers=self.headers
        )


def _body(**values: Any) -> Callable[[World], dict[str, Any]]:
    return lambda _world: values


M = "/meetings/{meeting_id}"
SUMMARY = {"overview": "Tổng quan mới", "key_points": [], "decisions": []}
RERUN = _body(from_stage="summarize")

ENDPOINTS = [
    Endpoint("GET", M, "read"),
    Endpoint("GET", f"{M}/audio", "read"),
    Endpoint("GET", f"{M}/transcript", "read"),
    Endpoint("GET", f"{M}/summary", "read"),
    Endpoint("GET", f"{M}/action-items", "read"),
    Endpoint("GET", f"{M}/export", "read", query="?format=txt"),
    Endpoint("GET", f"{M}/export", "read", query="?format=md"),
    Endpoint("GET", f"{M}/export", "read", query="?format=json"),
    Endpoint("GET", f"{M}/export", "read", query="?format=pdf"),
    Endpoint("GET", "/jobs/{job_id}", "read"),
    Endpoint("GET", f"{M}/export", "owner", query="?format=txt&variant=ai_original"),
    Endpoint("GET", f"{M}/edits", "owner"),
    Endpoint("PATCH", M, "owner", json=_body(title="Tên mới", version=1)),
    Endpoint("DELETE", M, "owner", ok=204),
    Endpoint(
        "PATCH", f"{M}/segments/{{segment_id}}", "owner", json=_body(text="Câu mới", version=2)
    ),
    Endpoint(
        "PATCH",
        f"{M}/speakers/{{speaker_id}}",
        "owner",
        json=_body(display_name="Anh Minh", version=2),
    ),
    Endpoint("PUT", f"{M}/summary", "owner", json=_body(content=SUMMARY, version=2)),
    Endpoint("POST", f"{M}/action-items", "owner", ok=201, json=_body(description="Việc mới")),
    Endpoint(
        "PATCH",
        f"{M}/action-items/{{item_id}}",
        "owner",
        json=_body(description="Việc sửa", version=2),
    ),
    Endpoint("DELETE", f"{M}/action-items/{{item_id}}", "owner", ok=204),
    Endpoint("POST", f"{M}/jobs", "owner", ok=202, json=RERUN),
    Endpoint("POST", f"{M}/retry", "owner", ok=202, json=RERUN),
    Endpoint("GET", f"{M}/shares", "owner", needs_sharing_api=True),
    Endpoint(
        "POST",
        f"{M}/shares",
        "owner",
        ok=201,
        json=lambda world: {"email": world.email("stranger")},
        needs_sharing_api=True,
    ),
    Endpoint("DELETE", f"{M}/shares/{{share_id}}", "owner", ok=204, needs_sharing_api=True),
]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    with open_world(tmp_path) as opened:
        yield opened


def _cases(roles: tuple[str, ...], kind: Kind | None = None) -> list[Any]:
    return [
        pytest.param(
            role,
            endpoint,
            id=f"{role}: {endpoint.name}",
            marks=waits_for_sharing if role in NEEDS_SHARING or endpoint.needs_sharing_api else (),
        )
        for endpoint in ENDPOINTS
        if kind in (None, endpoint.kind)
        for role in roles
    ]


def _prepare(world: World, role: str) -> None:
    if role in NEEDS_SHARING or not SHARING_PENDING:
        world.share_with_everyone()


def test_priv18_every_meeting_route_has_a_role() -> None:
    """Gồm cả `/retry`, là route không có trong OpenAPI."""
    assert routes_with("meeting_id", "job_id") == {(e.method, e.path) for e in ENDPOINTS}


@pytest.mark.parametrize(("role", "endpoint"), _cases(("owner",)))
def test_priv18_owner_keeps_every_action(world: World, role: str, endpoint: Endpoint) -> None:
    _prepare(world, role)
    response = endpoint.send(world, role)
    assert response.status_code == endpoint.ok, response.text


@pytest.mark.parametrize(("role", "endpoint"), _cases(VIEWERS, "read"))
def test_priv18_viewer_reads_without_what_the_owner_removed(
    world: World, role: str, endpoint: Endpoint
) -> None:
    _prepare(world, role)
    response = endpoint.send(world, role)
    assert response.status_code == endpoint.ok, response.text
    assert REMOVED not in _readable_text(response)
    if response.headers["content-type"].startswith("application/json"):
        assert _values(response.json(), "is_edited") <= {False}
        assert _values(response.json(), "ai_original") <= {None}
        assert _values(response.json(), "ai_content") <= {None}


@pytest.mark.parametrize(("role", "endpoint"), _cases(VIEWERS, "owner"))
def test_priv18_viewer_cannot_do_what_only_the_owner_may(
    world: World, role: str, endpoint: Endpoint
) -> None:
    _prepare(world, role)
    before = world.content()
    response = endpoint.send(world, role)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert REMOVED not in response.text
    assert world.content() == before


@pytest.mark.parametrize(("role", "endpoint"), _cases(OUTSIDERS))
def test_priv18_outsider_cannot_tell_the_meeting_exists(
    world: World, role: str, endpoint: Endpoint
) -> None:
    _prepare(world, role)
    before = world.content()
    response = endpoint.send(world, role)
    assert response.status_code == 404, response.text
    assert TITLE not in response.text
    assert world.content() == before

    if "{meeting_id}" in endpoint.path:
        missing = endpoint.send(world, role, meeting="00000000-0000-4000-8000-000000000000")
        assert missing.status_code == 404
        assert _error(missing) == _error(response)


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=lambda e: e.name)
def test_priv18_nobody_gets_in_without_a_session(world: World, endpoint: Endpoint) -> None:
    before = world.content()
    response = endpoint.send(world, None)
    assert response.status_code == 401
    assert world.content() == before


def test_priv18_removed_text_is_where_a_leak_would_show(world: World) -> None:
    """Chủ thấy chuỗi canary ở mọi nơi lưu bản AI, nên test người xem ở trên không xanh giả."""
    seen = {
        endpoint.name
        for endpoint in ENDPOINTS
        if endpoint.method == "GET" and not endpoint.needs_sharing_api
        if REMOVED in _readable_text(endpoint.send(world, "owner"))
    }
    assert seen == {
        f"GET {M}/transcript",
        f"GET {M}/summary",
        f"GET {M}/action-items",
        f"GET {M}/edits",
        f"GET {M}/export?format=txt&variant=ai_original",
    }


@waits_for_sharing
def test_priv18_lists_show_a_shared_meeting_only_to_current_viewers(world: World) -> None:
    world.share_with_everyone()

    def listed(who: str, scope: str) -> list[dict[str, Any]]:
        return world.done(who, "GET", f"/meetings?scope={scope}")["items"]

    for viewer in VIEWERS:
        assert listed(viewer, "owned") == []
        (meeting,) = listed(viewer, "shared")
        assert meeting["id"] == world.meeting
        assert (meeting["access"], meeting["owner_name"]) == ("viewer", "Người owner")
    for outsider in OUTSIDERS:
        assert listed(outsider, "owned") == listed(outsider, "shared") == []
    assert listed("owner", "shared") == []
    (own,) = listed("owner", "owned")
    assert (own["access"], own["owner_name"]) == ("owner", None)


@waits_for_sharing
def test_priv18_second_way_in_survives_the_first_being_revoked(world: World) -> None:
    """Được chia sẻ trực tiếp và qua nhóm: mất một đường vẫn xem được, mất cả hai thì không."""
    world.share_with_everyone()
    world.add_to_group("direct")
    shares = f"/meetings/{world.meeting}/shares"
    path = f"/meetings/{world.meeting}"

    world.done("owner", "DELETE", f"{shares}/{world.share}")
    assert world.call("direct", "GET", path).status_code == 200
    world.done("owner", "DELETE", f"/groups/{world.group}/members/{world.users['direct']}")
    assert world.call("direct", "GET", path).status_code == 404


GROUP = "/groups/{group_id}"
GROUP_ENDPOINTS = [
    ("GET", GROUP, None, 200),
    ("PATCH", GROUP, {"name": "Tên mới"}, 403),
    ("DELETE", GROUP, None, 403),
    ("POST", f"{GROUP}/members", {"email": "stranger@example.com"}, 403),
    ("DELETE", f"{GROUP}/members/{{user_id}}", None, 403),
]


def test_priv18_every_group_route_has_a_role() -> None:
    assert routes_with("group_id") == {(method, path) for method, path, _, _ in GROUP_ENDPOINTS}


@waits_for_sharing
@pytest.mark.parametrize(("method", "path", "json", "member_status"), GROUP_ENDPOINTS)
def test_priv18_group_is_managed_by_its_owner_and_hidden_from_outsiders(
    world: World, method: str, path: str, json: dict[str, Any] | None, member_status: int
) -> None:
    world.share_with_everyone()
    url = path.format(group_id=world.group, user_id=world.users["owner"])
    for who, expected in (("member", member_status), ("left", 404), ("stranger", 404)):
        assert world.call(who, method, url, json=json).status_code == expected, who
    detail = world.done("owner", "GET", f"/groups/{world.group}")
    assert detail["name"] == "Nhóm dự án"
    assert {m["user_id"] for m in detail["members"]} == {
        world.users["owner"],
        world.users["member"],
    }


def _error(response: Any) -> tuple[str, str]:
    error = response.json()["error"]
    return error["code"], error["message"]


def _readable_text(response: Any) -> str:
    if response.headers["content-type"].startswith("application/pdf"):
        return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)
    return response.text


def _values(data: Any, key: str) -> set[Any]:
    """Mọi giá trị của một field ở mọi độ sâu; giá trị dạng dict được đổi thành chuỗi."""
    if isinstance(data, list):
        return set().union(*(_values(item, key) for item in data))
    if not isinstance(data, dict):
        return set()
    found = {str(data[key]) if isinstance(data[key], dict) else data[key]} if key in data else set()
    return found.union(*(_values(value, key) for value in data.values()))
