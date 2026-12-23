"""Kiểm thử API nhóm, chia sẻ cuộc họp và danh sách được chia sẻ (BE-20)."""

import logging
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.edit_event import EditEvent
from app.db.models.group import Group, GroupMember
from app.db.models.idempotency import IdempotencyKey
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.schemas.group import GROUP_MAX_MEMBERS
from app.services.storage import LocalStorage, get_storage


@pytest.fixture
def test_db() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [
        User.__table__,
        Group.__table__,
        GroupMember.__table__,
        Meeting.__table__,
        MeetingShare.__table__,
        Job.__table__,
        Speaker.__table__,
        Segment.__table__,
        AIOutput.__table__,
        Summary.__table__,
        ActionItem.__table__,
        EditEvent.__table__,
        IdempotencyKey.__table__,
    ]
    Base.metadata.create_all(bind=engine, tables=tables)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine, tables=tables)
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
        email=email or f"user-{uuid.uuid4().hex[:8]}@example.com",
        display_name=name,
        password_hash="x",
    )
    db.add(u)
    db.commit()
    return u


def _meeting(db: Session, owner: User, title: str = "Họp nhóm", status: str = "ready") -> Meeting:
    m = Meeting(
        id=str(uuid.uuid4()),
        owner_id=owner.id,
        title=title,
        source="upload",
        status=status,
    )
    db.add(m)
    db.commit()
    return m


def _auth(client: TestClient, user: User) -> None:
    client.cookies.set("session_token", create_access_token(user.id))


def test_group_lifecycle_errors_and_privacy_logs(
    client: TestClient, test_db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """Kiểm đủ CRUD nhóm, các mã lỗi Đợt 1 và log không chứa tên nhóm hay email."""
    canary_group = "Nhóm CANARY_GROUP_NAME_91a"
    canary_email = "canary_member_91a@example.com"

    owner = _user(test_db, "Lan")
    member = _user(test_db, "Minh", email=canary_email)
    outsider = _user(test_db, "Nam")

    with caplog.at_level(logging.INFO):
        _auth(client, owner)
        created = client.post("/api/v1/groups", json={"name": canary_group})
        assert created.status_code == 201, created.text
        group_id = created.json()["id"]
        assert created.json()["member_count"] == 1
        assert created.json()["is_owner"] is True

        # Thêm thành viên bằng email (không phân biệt chữ hoa/thường)
        added = client.post(
            f"/api/v1/groups/{group_id}/members",
            json={"email": f"  {canary_email.upper()}  "},
        )
        assert added.status_code == 201, added.text
        assert added.json()["user_id"] == member.id
        assert added.json()["is_owner"] is False

        # ALREADY_GROUP_MEMBER (409)
        dup = client.post(f"/api/v1/groups/{group_id}/members", json={"email": canary_email})
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "ALREADY_GROUP_MEMBER"

        # USER_NOT_FOUND (404) khi email chưa đăng ký
        missing_email = client.post(
            f"/api/v1/groups/{group_id}/members", json={"email": "nobody@example.com"}
        )
        assert missing_email.status_code == 404
        assert missing_email.json()["error"]["code"] == "USER_NOT_FOUND"

        # USER_NOT_FOUND (404) khi xóa người không ở trong nhóm
        remove_absent = client.delete(f"/api/v1/groups/{group_id}/members/{outsider.id}")
        assert remove_absent.status_code == 404
        assert remove_absent.json()["error"]["code"] == "USER_NOT_FOUND"

        # GET /groups và GET /groups/{id} cho thành viên
        _auth(client, member)
        my_groups = client.get("/api/v1/groups")
        assert my_groups.status_code == 200
        assert len(my_groups.json()["items"]) == 1
        assert my_groups.json()["items"][0]["is_owner"] is False
        assert my_groups.json()["items"][0]["member_count"] == 2

        detail = client.get(f"/api/v1/groups/{group_id}")
        assert detail.status_code == 200
        assert [m["user_id"] for m in detail.json()["members"]] == [owner.id, member.id]

        # Thành viên thường gọi thao tác chỉ dành cho chủ nhóm -> 403 FORBIDDEN
        assert client.patch(f"/api/v1/groups/{group_id}", json={"name": "Đổi"}).status_code == 403
        assert (
            client.patch(f"/api/v1/groups/{group_id}", json={"name": "Đổi"}).json()["error"]["code"]
            == "FORBIDDEN"
        )
        assert client.delete(f"/api/v1/groups/{group_id}").status_code == 403
        assert (
            client.post(
                f"/api/v1/groups/{group_id}/members", json={"email": outsider.email}
            ).status_code
            == 403
        )
        assert client.delete(f"/api/v1/groups/{group_id}/members/{owner.id}").status_code == 403

        # Người ngoài -> 404 GROUP_NOT_FOUND trên mọi thao tác nhóm
        _auth(client, outsider)
        for method, path, body in (
            ("GET", f"/api/v1/groups/{group_id}", None),
            ("PATCH", f"/api/v1/groups/{group_id}", {"name": "X"}),
            ("DELETE", f"/api/v1/groups/{group_id}", None),
            ("POST", f"/api/v1/groups/{group_id}/members", {"email": outsider.email}),
            ("DELETE", f"/api/v1/groups/{group_id}/members/{member.id}", None),
        ):
            res = client.request(method, path, json=body)
            assert res.status_code == 404, f"{method} {path}"
            assert res.json()["error"]["code"] == "GROUP_NOT_FOUND"

        # Chủ nhóm đổi tên và xóa nhóm
        _auth(client, owner)
        renamed = client.patch(f"/api/v1/groups/{group_id}", json={"name": "Nhóm mới"})
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "Nhóm mới"

        deleted = client.delete(f"/api/v1/groups/{group_id}")
        assert deleted.status_code == 204
        assert client.get(f"/api/v1/groups/{group_id}").status_code == 404

    assert canary_group not in caplog.text
    assert canary_email not in caplog.text


def test_group_full_returns_409(client: TestClient, test_db: Session) -> None:
    """Nhóm đủ 50 thành viên thì thêm người thứ 51 trả 409 GROUP_FULL."""
    owner = _user(test_db, "Chủ nhóm")
    group = Group(id=str(uuid.uuid4()), name="Nhóm đông", owner_id=owner.id)
    test_db.add(group)
    test_db.flush()
    test_db.add(GroupMember(group_id=group.id, user_id=owner.id))

    for idx in range(GROUP_MAX_MEMBERS - 1):
        u = User(
            id=str(uuid.uuid4()),
            email=f"m{idx}@example.com",
            display_name=f"Member {idx}",
            password_hash="x",
        )
        test_db.add(u)
        test_db.flush()
        test_db.add(GroupMember(group_id=group.id, user_id=u.id))

    extra = _user(test_db, "Người thứ 51")
    test_db.commit()

    _auth(client, owner)
    res = client.post(f"/api/v1/groups/{group.id}/members", json={"email": extra.email})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "GROUP_FULL"


def test_leaving_or_removing_member_drops_their_shares_and_transfers_owner(
    client: TestClient, test_db: Session
) -> None:
    """Rời nhóm/bị xóa làm mất lượt chia sẻ của người đó cho nhóm; chủ rời thì chuyển đúng."""
    owner = _user(test_db, "Lan")
    earliest = _user(test_db, "Minh")
    later = _user(test_db, "Hoa")

    t0 = datetime(2026, 12, 1, 8, 0, 0, tzinfo=UTC)
    group = Group(id=str(uuid.uuid4()), name="Nhóm sản phẩm", owner_id=owner.id, created_at=t0)
    test_db.add(group)
    test_db.flush()
    test_db.add_all(
        [
            GroupMember(group_id=group.id, user_id=owner.id, joined_at=t0),
            GroupMember(group_id=group.id, user_id=later.id, joined_at=t0 + timedelta(hours=2)),
            GroupMember(group_id=group.id, user_id=earliest.id, joined_at=t0 + timedelta(hours=1)),
        ]
    )
    owner_meeting = _meeting(test_db, owner, "Họp của Lan")
    later_meeting = _meeting(test_db, later, "Họp của Hoa")
    test_db.add_all(
        [
            MeetingShare(meeting_id=owner_meeting.id, group_id=group.id),
            MeetingShare(meeting_id=later_meeting.id, group_id=group.id),
        ]
    )
    test_db.commit()

    # 1. Chủ xóa Hoa khỏi nhóm -> lượt chia sẻ cuộc họp của Hoa cho nhóm mất theo
    _auth(client, owner)
    assert client.delete(f"/api/v1/groups/{group.id}/members/{later.id}").status_code == 204
    assert (
        test_db.scalar(
            select(MeetingShare).where(
                MeetingShare.meeting_id == later_meeting.id,
                MeetingShare.group_id == group.id,
            )
        )
        is None
    )
    # Hoa không còn xem được cuộc họp của Lan qua nhóm nữa
    _auth(client, later)
    assert client.get(f"/api/v1/meetings/{owner_meeting.id}").status_code == 404

    # 2. Chủ (Lan) rời nhóm -> lượt chia sẻ của Lan cho nhóm mất; Minh (vào sớm nhất) thành chủ mới
    _auth(client, owner)
    assert client.delete(f"/api/v1/groups/{group.id}/members/{owner.id}").status_code == 204
    assert (
        test_db.scalar(
            select(MeetingShare).where(
                MeetingShare.meeting_id == owner_meeting.id,
                MeetingShare.group_id == group.id,
            )
        )
        is None
    )

    _auth(client, earliest)
    detail = client.get(f"/api/v1/groups/{group.id}")
    assert detail.status_code == 200
    assert detail.json()["is_owner"] is True
    assert detail.json()["member_count"] == 1
    assert detail.json()["members"][0]["user_id"] == earliest.id
    assert detail.json()["members"][0]["is_owner"] is True

    # 3. Người cuối cùng rời nhóm -> nhóm bị xóa
    assert client.delete(f"/api/v1/groups/{group.id}/members/{earliest.id}").status_code == 204
    assert test_db.get(Group, group.id) is None
