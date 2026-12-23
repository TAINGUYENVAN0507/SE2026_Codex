"""Kiểm thử API nhóm, chia sẻ cuộc họp và danh sách được chia sẻ (BE-20)."""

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
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.conversation import Conversation, ConversationRead, Message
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
        Conversation.__table__,
        Message.__table__,
        ConversationRead.__table__,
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


def test_share_endpoints_errors_dedup_and_access_fields(
    client: TestClient, test_db: Session
) -> None:
    """Kiểm API chia sẻ, mọi mã lỗi, không trùng dòng trên scope=shared và access/owner_name."""
    owner = _user(test_db, "Chị Lan")
    viewer = _user(test_db, "Anh Minh")
    stranger = _user(test_db, "Anh Nam")
    meeting = _meeting(test_db, owner, "Họp giao ban", status="processing")
    other_meeting = _meeting(test_db, owner, "Họp khác")

    _auth(client, owner)
    g1 = client.post("/api/v1/groups", json={"name": "Nhóm 1"}).json()["id"]
    g2 = client.post("/api/v1/groups", json={"name": "Nhóm 2"}).json()["id"]
    assert (
        client.post(f"/api/v1/groups/{g1}/members", json={"email": viewer.email}).status_code == 201
    )
    assert (
        client.post(f"/api/v1/groups/{g2}/members", json={"email": viewer.email}).status_code == 201
    )

    _auth(client, stranger)
    stranger_group = client.post("/api/v1/groups", json={"name": "Nhóm lạ"}).json()["id"]

    # Chủ chia sẻ cùng 1 cuộc họp qua 2 nhóm + trực tiếp cho viewer
    _auth(client, owner)
    s1 = client.post(f"/api/v1/meetings/{meeting.id}/shares", json={"group_id": g1})
    assert s1.status_code == 201
    assert s1.json()["kind"] == "group"

    # Chia sẻ lại cùng nhóm -> 200 với đúng bản ghi cũ
    s1_dup = client.post(f"/api/v1/meetings/{meeting.id}/shares", json={"group_id": g1})
    assert s1_dup.status_code == 200
    assert s1_dup.json()["id"] == s1.json()["id"]

    s2 = client.post(f"/api/v1/meetings/{meeting.id}/shares", json={"group_id": g2})
    assert s2.status_code == 201

    s3 = client.post(
        f"/api/v1/meetings/{meeting.id}/shares",
        json={"email": viewer.email.upper()},
    )
    assert s3.status_code == 201
    assert s3.json()["kind"] == "user"

    # Chia sẻ lại cùng email -> 200 với đúng bản ghi cũ
    s3_dup = client.post(f"/api/v1/meetings/{meeting.id}/shares", json={"email": viewer.email})
    assert s3_dup.status_code == 200
    assert s3_dup.json()["id"] == s3.json()["id"]

    # Mã lỗi: CANNOT_TARGET_SELF (422), USER_NOT_FOUND / GROUP_NOT_FOUND / SHARE_NOT_FOUND (404)
    self_share = client.post(f"/api/v1/meetings/{meeting.id}/shares", json={"email": owner.email})
    assert self_share.status_code == 422
    assert self_share.json()["error"]["code"] == "CANNOT_TARGET_SELF"

    no_user = client.post(
        f"/api/v1/meetings/{meeting.id}/shares", json={"email": "missing@example.com"}
    )
    assert no_user.status_code == 404
    assert no_user.json()["error"]["code"] == "USER_NOT_FOUND"

    not_in_group = client.post(
        f"/api/v1/meetings/{meeting.id}/shares", json={"group_id": stranger_group}
    )
    assert not_in_group.status_code == 404
    assert not_in_group.json()["error"]["code"] == "GROUP_NOT_FOUND"

    wrong_meeting_share = client.delete(
        f"/api/v1/meetings/{other_meeting.id}/shares/{s1.json()['id']}"
    )
    assert wrong_meeting_share.status_code == 404
    assert wrong_meeting_share.json()["error"]["code"] == "SHARE_NOT_FOUND"

    # Danh sách shares của chủ có đủ 3 lượt
    listed = client.get(f"/api/v1/meetings/{meeting.id}/shares")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 3

    # Chủ thấy access=owner, owner_name=None
    owner_list = client.get("/api/v1/meetings")
    assert owner_list.status_code == 200
    assert all(
        item["access"] == "owner" and item["owner_name"] is None
        for item in owner_list.json()["items"]
    )
    owner_detail = client.get(f"/api/v1/meetings/{meeting.id}")
    assert owner_detail.json()["access"] == "owner"
    assert owner_detail.json()["owner_name"] is None

    # Người xem gọi scope=shared: cuộc họp được chia sẻ 3 lần vẫn chỉ hiện 1 lần, total=1
    _auth(client, viewer)
    shared = client.get("/api/v1/meetings?scope=shared")
    assert shared.status_code == 200
    assert shared.json()["total"] == 1
    assert len(shared.json()["items"]) == 1
    assert shared.json()["items"][0]["id"] == meeting.id
    assert shared.json()["items"][0]["access"] == "viewer"
    assert shared.json()["items"][0]["owner_name"] == "Chị Lan"

    # Chi tiết cuộc họp (kể cả đang processing) điền access=viewer và owner_name
    viewer_detail = client.get(f"/api/v1/meetings/{meeting.id}")
    assert viewer_detail.status_code == 200
    assert viewer_detail.json()["access"] == "viewer"
    assert viewer_detail.json()["owner_name"] == "Chị Lan"

    # Người xem gọi mọi thao tác /shares -> 403 FORBIDDEN
    assert client.get(f"/api/v1/meetings/{meeting.id}/shares").status_code == 403
    assert (
        client.post(
            f"/api/v1/meetings/{meeting.id}/shares", json={"email": stranger.email}
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/meetings/{meeting.id}/shares/{s1.json()['id']}").status_code == 403
    )

    # Người lạ gọi /shares -> 404 MEETING_NOT_FOUND
    _auth(client, stranger)
    stranger_shares = client.get(f"/api/v1/meetings/{meeting.id}/shares")
    assert stranger_shares.status_code == 404
    assert stranger_shares.json()["error"]["code"] == "MEETING_NOT_FOUND"

    # Chủ thu hồi hết 3 lượt -> viewer mất quyền ngay
    _auth(client, owner)
    for share_id in (s1.json()["id"], s2.json()["id"], s3.json()["id"]):
        assert client.delete(f"/api/v1/meetings/{meeting.id}/shares/{share_id}").status_code == 204
    _auth(client, viewer)
    assert client.get("/api/v1/meetings?scope=shared").json()["total"] == 0
    assert client.get(f"/api/v1/meetings/{meeting.id}").status_code == 404


def test_shared_meeting_list_query_count_is_constant_from_1_to_20(
    client: TestClient, test_db: Session
) -> None:
    """GET /meetings?scope=shared có số truy vấn không đổi khi tăng từ 1 lên 20 cuộc họp."""
    owner_a = _user(test_db, "Chủ A")
    owner_b = _user(test_db, "Chủ B")
    viewer = _user(test_db, "Người xem")

    group = Group(id=str(uuid.uuid4()), name="Nhóm chung", owner_id=owner_a.id)
    test_db.add(group)
    test_db.flush()
    test_db.add_all(
        [
            GroupMember(group_id=group.id, user_id=owner_a.id),
            GroupMember(group_id=group.id, user_id=owner_b.id),
            GroupMember(group_id=group.id, user_id=viewer.id),
        ]
    )

    def add_shared_meeting(idx: int) -> None:
        owner = owner_a if idx % 2 == 0 else owner_b
        m = Meeting(
            id=str(uuid.uuid4()),
            owner_id=owner.id,
            title=f"Cuộc họp chia sẻ {idx}",
            source="upload",
            status="ready",
        )
        test_db.add(m)
        test_db.flush()
        test_db.add(Job(id=str(uuid.uuid4()), meeting_id=m.id, status="succeeded"))
        test_db.add(MeetingShare(meeting_id=m.id, group_id=group.id))
        if idx % 3 == 0:
            test_db.add(MeetingShare(meeting_id=m.id, user_id=viewer.id))

    add_shared_meeting(0)
    test_db.commit()

    _auth(client, viewer)
    queries: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    engine = test_db.bind
    assert engine is not None
    event.listen(engine, "before_cursor_execute", capture)
    try:
        queries.clear()
        res_1 = client.get("/api/v1/meetings?scope=shared&page_size=20")
        assert res_1.status_code == 200
        assert res_1.json()["total"] == 1
        count_1 = len(queries)

        for idx in range(1, 20):
            add_shared_meeting(idx)
        test_db.commit()

        queries.clear()
        res_20 = client.get("/api/v1/meetings?scope=shared&page_size=20")
        assert res_20.status_code == 200
        assert res_20.json()["total"] == 20
        assert len(res_20.json()["items"]) == 20
        count_20 = len(queries)
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert count_20 == count_1 <= 4, (
        f"Số truy vấn thay đổi hoặc vượt ngưỡng: 1 mục={count_1}, 20 mục={count_20}"
    )
