"""Kiểm thử quyền người xem cuộc họp chia sẻ và ẩn bản AI gốc (BE-20, PRIV-18)."""

import io
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import create_engine, delete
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
from app.services.storage import LocalStorage, get_storage

AI_SECRET = "CANARY_AI_ORIGINAL_REMOVED_BY_OWNER_9a2f"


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
def app_client(test_db: Session, storage: LocalStorage) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield test_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _mk_user(db: Session, name: str) -> User:
    user = User(
        id=str(uuid.uuid4()),
        email=f"{name}-{uuid.uuid4().hex[:6]}@example.com",
        display_name=name,
        password_hash="x",
    )
    db.add(user)
    db.flush()
    return user


def _seed_shared_meeting(db: Session, storage: LocalStorage) -> dict[str, object]:
    owner = _mk_user(db, "Lan")
    direct_viewer = _mk_user(db, "Minh")
    group_viewer = _mk_user(db, "Hoa")
    stranger = _mk_user(db, "Nam")

    group = Group(id=str(uuid.uuid4()), name="Nhóm kỹ thuật", owner_id=owner.id)
    db.add(group)
    db.flush()
    db.add_all(
        [
            GroupMember(group_id=group.id, user_id=owner.id),
            GroupMember(group_id=group.id, user_id=group_viewer.id),
        ]
    )

    meeting_id = str(uuid.uuid4())
    meeting = Meeting(
        id=meeting_id,
        owner_id=owner.id,
        title="Họp tổng kết quý",
        source="upload",
        status="ready",
        duration_sec=15.0,
        meeting_date="2026-12-23",
        audio_path=f"audio/{meeting_id}/original.wav",
        version=1,
    )
    db.add(meeting)
    db.flush()

    audio_path = storage.get_audio_path(meeting_id, "wav")
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    audio_path.write_bytes(b"RIFF0000WAVEfmt ")

    job = Job(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        status="succeeded",
        stage="summarize",
        progress=1.0,
    )
    spk1 = Speaker(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        label="SPEAKER_00",
        default_name="Speaker 1",
        display_name="Chị Lan",
        version=2,
    )
    spk2 = Speaker(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        label="SPEAKER_01",
        default_name="Speaker 2",
        display_name="Anh Minh",
        version=1,
    )
    db.add_all([job, spk1, spk2])
    db.flush()

    segment = Segment(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        idx=0,
        start_sec=0.0,
        end_sec=10.0,
        speaker_id=spk1.id,
        ai_speaker_id=spk2.id,
        text="Nội dung đã biên tập sạch sẽ.",
        ai_text=f"Bản gốc AI có {AI_SECRET}",
        version=2,
    )
    summary = Summary(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        status="ready",
        content={
            "overview": "Tóm tắt hiện tại đã duyệt.",
            "key_points": [{"text": "Ý chính sạch", "evidence_segment_ids": [segment.id]}],
            "decisions": [{"text": "Quyết định sạch", "evidence_segment_ids": [segment.id]}],
        },
        ai_content={
            "overview": f"Tóm tắt AI gốc chứa {AI_SECRET}",
            "key_points": [{"text": AI_SECRET, "evidence_segment_ids": [segment.id]}],
            "decisions": [],
        },
        version=2,
    )
    action_item = ActionItem(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        description="Gửi báo cáo quý",
        assignee_name="Chị Lan",
        status="open",
        source="ai",
        ai_original={
            "description": f"Việc AI gốc chứa {AI_SECRET}",
            "assignee_name": "Speaker 1",
            "due_date": None,
            "due_date_text": None,
        },
        evidence_segment_ids=[segment.id],
        version=2,
    )
    edit_event = EditEvent(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        actor_id=owner.id,
        entity_type="segment",
        entity_id=segment.id,
        action="update",
        field="text",
        before={"text": f"Bản gốc AI có {AI_SECRET}"},
        after={"text": "Nội dung đã biên tập sạch sẽ."},
        entity_version_after=2,
    )
    direct_share = MeetingShare(meeting_id=meeting_id, user_id=direct_viewer.id)
    group_share = MeetingShare(meeting_id=meeting_id, group_id=group.id)
    db.add_all([segment, summary, action_item, edit_event, direct_share, group_share])
    db.commit()

    return {
        "owner": owner,
        "direct_viewer": direct_viewer,
        "group_viewer": group_viewer,
        "stranger": stranger,
        "group": group,
        "meeting": meeting,
        "job": job,
        "speaker": spk1,
        "segment": segment,
        "action_item": action_item,
        "direct_share": direct_share,
    }


def _as_user(client: TestClient, user: User) -> None:
    client.cookies.set("session_token", create_access_token(user.id))


@pytest.mark.parametrize("viewer_key", ["direct_viewer", "group_viewer"])
def test_viewer_reads_current_version_without_ai_original(
    app_client: TestClient, test_db: Session, storage: LocalStorage, viewer_key: str
) -> None:
    """Người xem đọc và xuất bản hiện tại nhưng tuyệt đối không thấy bản AI gốc."""
    data = _seed_shared_meeting(test_db, storage)
    viewer = data[viewer_key]
    meeting: Meeting = data["meeting"]  # type: ignore[assignment]
    job: Job = data["job"]  # type: ignore[assignment]
    assert isinstance(viewer, User)

    _as_user(app_client, viewer)

    # 1. GET /meetings/{id}
    detail = app_client.get(f"/api/v1/meetings/{meeting.id}")
    assert detail.status_code == 200
    assert AI_SECRET not in detail.text
    assert all(spk["is_edited"] is False for spk in detail.json()["speakers"])

    # 2. GET /jobs/{id}
    job_res = app_client.get(f"/api/v1/jobs/{job.id}")
    assert job_res.status_code == 200
    assert job_res.json()["id"] == job.id

    # 3. GET /meetings/{id}/audio
    audio_res = app_client.get(f"/api/v1/meetings/{meeting.id}/audio")
    assert audio_res.status_code == 200
    assert audio_res.content.startswith(b"RIFF")

    # 4. GET /meetings/{id}/transcript: ai_text==text, ai_speaker_id==speaker_id, is_edited=False
    tr_res = app_client.get(f"/api/v1/meetings/{meeting.id}/transcript")
    assert tr_res.status_code == 200
    assert AI_SECRET not in tr_res.text
    seg = tr_res.json()["segments"][0]
    assert seg["ai_text"] == seg["text"] == "Nội dung đã biên tập sạch sẽ."
    assert seg["ai_speaker_id"] == seg["speaker_id"]
    assert seg["is_edited"] is False
    assert all(spk["is_edited"] is False for spk in tr_res.json()["speakers"])

    # 5. GET /meetings/{id}/summary: ai_content=None, is_edited=False
    sum_res = app_client.get(f"/api/v1/meetings/{meeting.id}/summary")
    assert sum_res.status_code == 200
    assert AI_SECRET not in sum_res.text
    assert sum_res.json()["ai_content"] is None
    assert sum_res.json()["is_edited"] is False

    # 6. GET /meetings/{id}/action-items: ai_original=None, is_edited=False
    act_res = app_client.get(f"/api/v1/meetings/{meeting.id}/action-items")
    assert act_res.status_code == 200
    assert AI_SECRET not in act_res.text
    item = act_res.json()["items"][0]
    assert item["ai_original"] is None
    assert item["is_edited"] is False

    # 7. GET /meetings/{id}/export ở cả 4 định dạng (txt, md, json, pdf) với variant=current
    for fmt in ("txt", "md", "json", "pdf"):
        exp_res = app_client.get(f"/api/v1/meetings/{meeting.id}/export?format={fmt}")
        assert exp_res.status_code == 200, fmt
        if fmt == "pdf":
            reader = PdfReader(io.BytesIO(exp_res.content))
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
            assert AI_SECRET not in extracted
            assert AI_SECRET.encode("utf-8") not in exp_res.content
        else:
            assert AI_SECRET not in exp_res.text


@pytest.mark.parametrize("viewer_key", ["direct_viewer", "group_viewer"])
def test_viewer_is_forbidden_from_write_history_and_ai_original_export(
    app_client: TestClient, test_db: Session, storage: LocalStorage, viewer_key: str
) -> None:
    """Người xem gọi mọi thao tác ghi, xem lịch sử hoặc xuất bản AI gốc đều nhận 403 FORBIDDEN."""
    data = _seed_shared_meeting(test_db, storage)
    viewer = data[viewer_key]
    meeting: Meeting = data["meeting"]  # type: ignore[assignment]
    segment: Segment = data["segment"]  # type: ignore[assignment]
    speaker: Speaker = data["speaker"]  # type: ignore[assignment]
    action_item: ActionItem = data["action_item"]  # type: ignore[assignment]
    assert isinstance(viewer, User)

    _as_user(app_client, viewer)

    forbidden_calls = [
        ("GET", f"/api/v1/meetings/{meeting.id}/edits", None),
        ("GET", f"/api/v1/meetings/{meeting.id}/export?format=txt&variant=ai_original", None),
        ("GET", f"/api/v1/meetings/{meeting.id}/export?format=json&variant=ai_original", None),
        ("PATCH", f"/api/v1/meetings/{meeting.id}", {"title": "Đổi tên", "version": 1}),
        ("DELETE", f"/api/v1/meetings/{meeting.id}", None),
        (
            "PATCH",
            f"/api/v1/meetings/{meeting.id}/segments/{segment.id}",
            {"text": "Sửa câu", "version": 2},
        ),
        (
            "PATCH",
            f"/api/v1/meetings/{meeting.id}/speakers/{speaker.id}",
            {"display_name": "Tên khác", "version": 2},
        ),
        (
            "PUT",
            f"/api/v1/meetings/{meeting.id}/summary",
            {
                "content": {"overview": "Sửa", "key_points": [], "decisions": []},
                "version": 2,
            },
        ),
        (
            "POST",
            f"/api/v1/meetings/{meeting.id}/action-items",
            {"description": "Thêm việc mới"},
        ),
        (
            "PATCH",
            f"/api/v1/meetings/{meeting.id}/action-items/{action_item.id}",
            {"description": "Sửa việc", "version": 2},
        ),
        ("DELETE", f"/api/v1/meetings/{meeting.id}/action-items/{action_item.id}", None),
        ("POST", f"/api/v1/meetings/{meeting.id}/jobs", {"from_stage": "summarize"}),
    ]

    for method, url, body in forbidden_calls:
        res = app_client.request(method, url, json=body)
        assert res.status_code == 403, f"{method} {url} -> {res.status_code}: {res.text}"
        assert res.json()["error"]["code"] == "FORBIDDEN", f"{method} {url}"


def test_stranger_and_revoked_viewer_receive_404_and_audio_keeps_not_found_code(
    app_client: TestClient, test_db: Session, storage: LocalStorage
) -> None:
    """Người lạ, người bị thu hồi và người rời nhóm nhận 404; /audio giữ mã NOT_FOUND."""
    data = _seed_shared_meeting(test_db, storage)
    stranger: User = data["stranger"]  # type: ignore[assignment]
    direct_viewer: User = data["direct_viewer"]  # type: ignore[assignment]
    group_viewer: User = data["group_viewer"]  # type: ignore[assignment]
    group: Group = data["group"]  # type: ignore[assignment]
    meeting: Meeting = data["meeting"]  # type: ignore[assignment]
    job: Job = data["job"]  # type: ignore[assignment]
    direct_share: MeetingShare = data["direct_share"]  # type: ignore[assignment]

    _as_user(app_client, stranger)
    audio_res = app_client.get(f"/api/v1/meetings/{meeting.id}/audio")
    assert audio_res.status_code == 404
    assert audio_res.json()["error"]["code"] == "NOT_FOUND"

    for path in (
        f"/api/v1/meetings/{meeting.id}",
        f"/api/v1/meetings/{meeting.id}/transcript",
        f"/api/v1/meetings/{meeting.id}/summary",
        f"/api/v1/meetings/{meeting.id}/action-items",
        f"/api/v1/meetings/{meeting.id}/edits",
        f"/api/v1/meetings/{meeting.id}/export?variant=current",
        f"/api/v1/meetings/{meeting.id}/export?variant=ai_original",
        f"/api/v1/jobs/{job.id}",
    ):
        res = app_client.get(path)
        assert res.status_code == 404, f"stranger GET {path} -> {res.status_code}"

    # Thu hồi lượt chia sẻ trực tiếp -> mất quyền ngay ở request kế tiếp
    test_db.execute(delete(MeetingShare).where(MeetingShare.id == direct_share.id))
    test_db.commit()
    _as_user(app_client, direct_viewer)
    assert app_client.get(f"/api/v1/meetings/{meeting.id}").status_code == 404
    assert app_client.get(f"/api/v1/jobs/{job.id}").status_code == 404

    # Rời nhóm -> mất quyền xem ngay ở request kế tiếp
    test_db.execute(
        delete(GroupMember).where(
            GroupMember.group_id == group.id, GroupMember.user_id == group_viewer.id
        )
    )
    test_db.commit()
    _as_user(app_client, group_viewer)
    assert app_client.get(f"/api/v1/meetings/{meeting.id}").status_code == 404
    assert app_client.get(f"/api/v1/meetings/{meeting.id}/audio").status_code == 404
