"""Dữ liệu và thao tác dùng chung cho test quyền theo vai (PRIV-18) và chat (PRIV-19).

Mọi lượt chia sẻ được tạo qua API, đúng như người dùng làm, nên test không phụ thuộc cách lưu.
"""

import inspect
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import conversations, groups, shares
from app.core.security import create_access_token
from app.db.models import (
    ActionItem,
    AIOutput,
    Base,
    EditEvent,
    Job,
    Meeting,
    Segment,
    Speaker,
    Summary,
    User,
)
from app.db.session import get_db
from app.main import create_app
from app.services.storage import LocalStorage, get_storage

PEOPLE = ("owner", "direct", "member", "revoked", "left", "stranger")
VIEWERS = ("direct", "member")
OUTSIDERS = ("revoked", "left", "stranger")
NEEDS_SHARING = ("direct", "member", "revoked", "left")

REMOVED = "CANARY_CHU_DA_BO_7f3a"
TITLE = "CANARY_TIEU_DE_21bc"


class NotBuiltYet(Exception):
    """API đã có hợp đồng nhưng còn trả 501."""


def _is_pending(*modules: Any) -> bool:
    return any("not_ready" in inspect.getsource(module) for module in modules)


SHARING_PENDING = _is_pending(groups, shares)
CHAT_PENDING = SHARING_PENDING or _is_pending(conversations)

# Tự hết hiệu lực khi router không còn gọi not_ready(), nên người viết API không phải sửa test.
waits_for_sharing = pytest.mark.xfail(
    SHARING_PENDING, raises=NotBuiltYet, strict=True, reason="Chờ API nhóm và chia sẻ (BE-20)"
)
waits_for_chat = pytest.mark.xfail(
    CHAT_PENDING, raises=NotBuiltYet, strict=True, reason="Chờ API tin nhắn (BE-21)"
)


def routes_with(*parameters: str) -> set[tuple[str, str]]:
    """Mọi (method, đường dẫn) có một trong các tham số, kể cả route không có trong OpenAPI."""
    return {
        (method, route.path.removeprefix("/api/v1"))
        for route in iter_route_contexts(create_app().routes)
        for method in route.methods or ()
        if any(f"{{{name}}}" in route.path for name in parameters)
    }


class World:
    """Một cuộc họp của owner và những người có quan hệ khác nhau với nó."""

    def __init__(self, client: TestClient, db: Session) -> None:
        self.client = client
        self.db = db
        self.users = {name: str(uuid.uuid4()) for name in PEOPLE}
        self.meeting = str(uuid.uuid4())
        self.job = str(uuid.uuid4())
        self.speaker = str(uuid.uuid4())
        self.segment = str(uuid.uuid4())
        self.item = str(uuid.uuid4())
        self.group = str(uuid.uuid4())
        self.share = str(uuid.uuid4())
        self._add_people_and_meeting()

    def email(self, name: str) -> str:
        return f"{name}@example.com"

    def call(self, who: str | None, method: str, path: str, **kwargs: Any) -> Response:
        """Gọi API với tư cách một người; None là chưa đăng nhập."""
        self.client.cookies.clear()
        if who is not None:
            self.client.cookies.set("session_token", create_access_token(self.users[who]))
        response = self.client.request(method, f"/api/v1{path}", **kwargs)
        self.db.expire_all()
        if response.status_code == 501:
            raise NotBuiltYet(f"{method} {path}")
        return response

    def done(self, who: str, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """Gọi API và bắt buộc thành công."""
        response = self.call(who, method, path, **kwargs)
        assert response.status_code in (200, 201, 204), (method, path, response.text)
        return response.json() if response.content else {}

    def share_with_everyone(self) -> None:
        """direct: chia sẻ trực tiếp; member: qua nhóm; revoked: đã thu hồi; left: đã rời nhóm."""
        self.group = self.done("owner", "POST", "/groups", json={"name": "Nhóm dự án"})["id"]
        for name in ("member", "left"):
            self.add_to_group(name)
        shares_path = f"/meetings/{self.meeting}/shares"
        self.done("owner", "POST", shares_path, json={"group_id": self.group})
        self.share = self.done("owner", "POST", shares_path, json={"email": self.email("direct")})[
            "id"
        ]
        revoked = self.done("owner", "POST", shares_path, json={"email": self.email("revoked")})
        for name in NEEDS_SHARING:
            response = self.call(name, "GET", f"/meetings/{self.meeting}")
            assert response.status_code == 200, f"{name} chưa xem được sau khi được chia sẻ"
        self.done("owner", "DELETE", f"{shares_path}/{revoked['id']}")
        self.done("left", "DELETE", f"/groups/{self.group}/members/{self.users['left']}")

    def add_to_group(self, name: str) -> None:
        self.done(
            "owner", "POST", f"/groups/{self.group}/members", json={"email": self.email(name)}
        )

    def content(self) -> dict[str, list[Any]]:
        """Toàn bộ dữ liệu cuộc họp, để chắc rằng một lệnh bị từ chối không đổi gì."""
        self.db.expire_all()
        tables = (Meeting, Job, Speaker, Segment, Summary, ActionItem, EditEvent)
        return {
            model.__tablename__: [
                tuple(row) for row in self.db.execute(select(model.__table__)).all()
            ]
            for model in tables
        }

    def _add_people_and_meeting(self) -> None:
        now = datetime.now(UTC)
        self.db.add_all(
            User(
                id=user_id,
                email=self.email(name),
                display_name=f"Người {name}",
                password_hash="mock",
            )
            for name, user_id in self.users.items()
        )
        self.db.flush()
        self.db.add(
            Meeting(
                id=self.meeting,
                owner_id=self.users["owner"],
                title=TITLE,
                source="upload",
                status="ready",
                audio_path=f"audio/{self.meeting}/original.wav",
                version=1,
            )
        )
        self.db.flush()
        self.db.add_all(
            [
                Job(id=self.job, meeting_id=self.meeting, status="succeeded", stage="summarize"),
                Speaker(
                    id=self.speaker,
                    meeting_id=self.meeting,
                    label="SPEAKER_00",
                    default_name="Speaker 1",
                    display_name="Chị Lan",
                    version=2,
                ),
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                Segment(
                    id=self.segment,
                    meeting_id=self.meeting,
                    idx=0,
                    start_sec=0.0,
                    end_sec=5.0,
                    speaker_id=self.speaker,
                    ai_speaker_id=self.speaker,
                    text="Câu đã sửa",
                    ai_text=REMOVED,
                    version=2,
                ),
                Summary(
                    id=str(uuid.uuid4()),
                    meeting_id=self.meeting,
                    status="ready",
                    content={"overview": "Tổng quan đã sửa", "key_points": [], "decisions": []},
                    ai_content={"overview": REMOVED, "key_points": [], "decisions": []},
                    version=2,
                ),
                ActionItem(
                    id=self.item,
                    meeting_id=self.meeting,
                    description="Việc đã sửa",
                    status="open",
                    source="ai",
                    ai_original={
                        "description": REMOVED,
                        "assignee_name": None,
                        "due_date": None,
                        "due_date_text": None,
                    },
                    version=2,
                ),
                ActionItem(
                    id=str(uuid.uuid4()),
                    meeting_id=self.meeting,
                    description=f"{REMOVED} việc đã xóa",
                    status="open",
                    source="user",
                    deleted_at=now,
                    version=2,
                ),
                AIOutput(
                    id=str(uuid.uuid4()),
                    meeting_id=self.meeting,
                    job_id=self.job,
                    stage="merge",
                    payload={"text": REMOVED},
                ),
                EditEvent(
                    id=str(uuid.uuid4()),
                    meeting_id=self.meeting,
                    actor_id=self.users["owner"],
                    entity_type="segment",
                    entity_id=self.segment,
                    action="update",
                    field="text",
                    before=REMOVED,
                    after="Câu đã sửa",
                    entity_version_after=2,
                    request_id="req_priv18",
                ),
            ]
        )
        self.db.commit()


@contextmanager
def open_world(tmp_path: Path) -> Iterator[World]:
    """Dựng ứng dụng với database SQLite riêng cho một test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enforce_foreign_keys(connection: Any, _record: Any) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    app = create_app()

    def _db() -> Iterator[Session]:
        yield db

    storage = LocalStorage(base_dir=tmp_path)
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        with TestClient(app) as client:
            world = World(client, db)
            audio = storage.get_audio_path(world.meeting, "wav")
            audio.parent.mkdir(parents=True)
            audio.write_bytes(b"RIFF" + b"\0" * 64)
            yield world
    finally:
        db.close()
        engine.dispose()
