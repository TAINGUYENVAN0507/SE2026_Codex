"""Xóa cuộc họp và xóa tài khoản trên Postgres đã migrate thật (AD-018, BE-18).

Các test xóa trong `tests/api/` và `tests/privacy/` dùng SQLite in-memory và tự viết lại
trigger `edit_events`. Ở đây schema, FK cascade và trigger lấy từ migration Alembic, nên
test bắt được lỗi chỉ có trên Postgres. Mọi bảng đều có dữ liệu, gồm `jobs`, `ai_outputs`
và `edit_events` mà các test SQLite chưa điền đủ.
"""

import json
import logging
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.edit_event import EditEvent
from app.db.models.failed_upload import FailedUploadCleanup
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
from app.services.storage import LocalStorage, Storage, StorageError, get_storage
from app.worker import runner

CANARY = "CANARY_PG_ERASURE_5e1c"
pytestmark = pytest.mark.pg_concurrent


@pytest.fixture
def storage(tmp_path: Path) -> Storage:
    return LocalStorage(base_dir=tmp_path)


def _client(
    db: Session, storage: Storage, user: User, *, raise_server_exceptions: bool = True
) -> TestClient:
    app = create_app()

    def _db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_storage] = lambda: storage
    return TestClient(
        app,
        cookies={"session_token": create_access_token(user.id)},
        raise_server_exceptions=raise_server_exceptions,
    )


def _user(db: Session, name: str) -> User:
    user = User(
        id=str(uuid.uuid4()),
        email=f"{name}-{uuid.uuid4().hex[:8]}@example.com",
        display_name=f"{name} {CANARY}" if name == "owner" else name,
        password_hash="x",
    )
    db.add(user)
    db.commit()
    return user


def _seed_meeting(db: Session, storage: Storage, owner: User, *, canary: bool = True) -> str:
    """Một cuộc họp có dữ liệu ở mọi bảng con, audio và artifact trên đĩa."""
    mark = CANARY if canary else "an toàn"
    meeting_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    db.add(
        Meeting(
            id=meeting_id,
            owner_id=owner.id,
            title=f"Họp {mark}",
            source="upload",
            status="ready",
            meeting_date="2026-11-13",
            duration_sec=10.0,
            audio_path=f"audio/{meeting_id}/original.wav",
            version=1,
        )
    )
    db.flush()
    db.add(
        Job(
            id=job_id,
            meeting_id=meeting_id,
            status="succeeded",
            stage="summarize",
            progress=1.0,
            attempt=1,
            max_attempts=3,
            error_message=f"lỗi {mark}",
        )
    )
    speaker_id = str(uuid.uuid4())
    db.add(
        Speaker(
            id=speaker_id,
            meeting_id=meeting_id,
            label="SPEAKER_00",
            default_name="Speaker 1",
            display_name=f"Người nói {mark}",
            version=1,
        )
    )
    db.flush()
    db.add_all(
        [
            Segment(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                idx=0,
                start_sec=0.0,
                end_sec=5.0,
                speaker_id=speaker_id,
                ai_speaker_id=speaker_id,
                text=f"Lời thoại {mark}",
                ai_text=f"AI {mark}",
                version=1,
            ),
            Summary(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                status="ready",
                content={"overview": f"Tóm tắt {mark}", "key_points": [], "decisions": []},
                ai_content={"overview": f"AI {mark}", "key_points": [], "decisions": []},
                version=1,
            ),
            ActionItem(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                description=f"Việc {mark}",
                status="open",
                source="ai",
                version=1,
            ),
            AIOutput(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                job_id=job_id,
                stage="summarize",
                payload={"overview": f"Thô {mark}"},
            ),
            EditEvent(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                actor_id=owner.id,
                entity_type="speaker",
                entity_id=speaker_id,
                action="update",
                field="display_name",
                before={"display_name": "Speaker 1"},
                after={"display_name": f"Người nói {mark}"},
                entity_version_after=2,
            ),
            IdempotencyKey(
                id=str(uuid.uuid4()),
                user_id=owner.id,
                key=f"KEY-{uuid.uuid4().hex}",
                endpoint="/api/v1/meetings",
                status="completed",
                response_code=201,
                response_body={"id": meeting_id, "title": f"Họp {mark}"},
            ),
        ]
    )
    db.commit()

    audio = storage.get_audio_path(meeting_id, "wav")
    audio.parent.mkdir(parents=True, exist_ok=True)
    audio.write_text(f"AUDIO {mark}", encoding="utf-8")
    art = Path(storage.base_dir) / "artifacts" / meeting_id / job_id
    art.mkdir(parents=True, exist_ok=True)
    (art / "transcript.json").write_text(json.dumps({"text": mark}), encoding="utf-8")
    return meeting_id


def _canary_hits(db: Session, storage: Storage) -> list[str]:
    db.expire_all()
    hits = []
    for table in Base.metadata.sorted_tables:
        for row in db.execute(select(table)).fetchall():
            for col, val in dict(row._mapping).items():
                text = json.dumps(val, default=str) if isinstance(val, dict | list) else str(val)
                if CANARY in text:
                    hits.append(f"{table.name}.{col}")
    for path in Path(storage.base_dir).rglob("*"):
        if CANARY in path.name or (
            path.is_file() and CANARY in path.read_text(encoding="utf-8", errors="ignore")
        ):
            hits.append(str(path.relative_to(storage.base_dir)))
    return hits


def _counts(db: Session, meeting_id: str) -> dict[str, int]:
    models = [Job, Speaker, Segment, Summary, ActionItem, AIOutput, EditEvent]
    return {
        m.__tablename__: len(db.execute(select(m).where(m.meeting_id == meeting_id)).all())
        for m in models
    }


def test_delete_meeting_on_migrated_postgres(
    db_session: Session, storage: Storage, caplog: pytest.LogCaptureFixture
) -> None:
    owner = _user(db_session, "owner")
    meeting_id = _seed_meeting(db_session, storage, owner)
    other_id = _seed_meeting(db_session, storage, owner, canary=False)
    assert set(_counts(db_session, meeting_id).values()) == {1}

    with caplog.at_level(logging.INFO):
        res = _client(db_session, storage, owner).delete(f"/api/v1/meetings/{meeting_id}")
    assert res.status_code == 204, res.text

    assert db_session.get(Meeting, meeting_id) is None
    assert set(_counts(db_session, meeting_id).values()) == {0}
    # Cuộc họp khác của cùng người dùng còn nguyên, kể cả edit_events (trigger chỉ cho xóa
    # khi meeting cha đã bị xóa).
    assert set(_counts(db_session, other_id).values()) == {1}
    hits = [h for h in _canary_hits(db_session, storage) if not h.startswith("users.")]
    assert hits == []
    assert not (Path(storage.base_dir) / "audio" / meeting_id).exists()
    assert not (Path(storage.base_dir) / "artifacts" / meeting_id).exists()
    assert (Path(storage.base_dir) / "audio" / other_id).exists()
    assert CANARY not in caplog.text


def test_delete_account_on_migrated_postgres(
    db_session: Session, storage: Storage, caplog: pytest.LogCaptureFixture
) -> None:
    owner = _user(db_session, "owner")
    bystander = _user(db_session, "bystander")
    owned = [_seed_meeting(db_session, storage, owner) for _ in range(2)]
    kept = _seed_meeting(db_session, storage, bystander, canary=False)

    with caplog.at_level(logging.INFO):
        res = _client(db_session, storage, owner).delete("/api/v1/auth/me")
    assert res.status_code == 204, res.text

    assert db_session.get(User, owner.id) is None
    for meeting_id in owned:
        assert db_session.get(Meeting, meeting_id) is None
        assert set(_counts(db_session, meeting_id).values()) == {0}
    assert _canary_hits(db_session, storage) == []
    assert (
        db_session.execute(select(IdempotencyKey).where(IdempotencyKey.user_id == owner.id)).first()
        is None
    )
    assert db_session.get(User, bystander.id) is not None
    assert set(_counts(db_session, kept).values()) == {1}
    assert CANARY not in caplog.text


def test_account_erasure_resumes_after_storage_recovers(
    db_session: Session, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = _user(db_session, "owner")
    owned = {_seed_meeting(db_session, storage, owner) for _ in range(2)}
    client = _client(db_session, storage, owner)
    original = storage.delete_meeting_files
    removed = []

    def fail_second(meeting_id: str) -> None:
        if removed:
            raise StorageError("CANARY_ERASURE_IO")
        original(meeting_id)
        removed.append(meeting_id)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "delete_meeting_files", fail_second)
        response = client.delete("/api/v1/auth/me")
    assert response.status_code == 500
    assert "CANARY_ERASURE_IO" not in response.text
    assert db_session.get(Meeting, removed[0]) is None
    pending = (owned - set(removed)).pop()
    assert db_session.get(Meeting, pending) is not None
    assert set(_counts(db_session, pending).values()) == {1}
    assert storage.get_audio_path(pending, "wav").is_file()

    assert client.delete("/api/v1/auth/me").status_code == 204
    assert db_session.get(User, owner.id) is None
    remaining_key = select(IdempotencyKey).where(IdempotencyKey.user_id == owner.id)
    assert db_session.scalar(remaining_key) is None
    for meeting_id in owned:
        assert db_session.get(Meeting, meeting_id) is None
        assert set(_counts(db_session, meeting_id).values()) == {0}
        assert not storage.get_audio_dir(meeting_id).exists()
        assert not storage.has_meeting_artifacts(meeting_id)


def test_account_erasure_retries_failed_upload_files(
    db_session: Session,
    storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    owner = _user(db_session, "owner")
    owner_id = owner.id
    bystander_id = _user(db_session, "bystander").id
    other_upload = str(uuid.uuid4())
    storage.save_upload(other_upload, "wav", b"sample")
    db_session.add(FailedUploadCleanup(meeting_id=other_upload, owner_id=bystander_id))
    db_session.commit()
    client = _client(db_session, storage, owner)

    def reject_audio(**_kwargs) -> None:
        raise APIError(code="AUDIO_INVALID", message="Tệp âm thanh lỗi", status_code=422)

    def block_cleanup(_meeting_id: str) -> None:
        raise StorageError("CANARY_FAILED_UPLOAD")

    with monkeypatch.context() as patch:
        patch.setattr("app.api.v1.meetings.probe_audio", reject_audio)
        patch.setattr(storage, "delete_meeting_files", block_cleanup)
        upload = client.post(
            "/api/v1/meetings",
            data={"consent_confirmed": "true"},
            files={"file": ("sample.wav", b"sample", "audio/wav")},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert upload.status_code == 422, upload.text
        delete = client.delete("/api/v1/auth/me")
        assert delete.status_code == 500, delete.text
        assert "CANARY_FAILED_UPLOAD" not in upload.text + delete.text

    pending_id = db_session.scalar(
        select(FailedUploadCleanup.meeting_id).where(FailedUploadCleanup.owner_id == owner_id)
    )
    assert pending_id is not None
    assert db_session.get(User, owner_id) is not None
    assert storage.get_audio_path(pending_id, "wav").is_file()

    assert client.delete("/api/v1/auth/me").status_code == 204
    assert db_session.get(User, owner_id) is None
    assert db_session.get(FailedUploadCleanup, pending_id) is None
    assert not storage.get_audio_dir(pending_id).exists()
    assert db_session.get(FailedUploadCleanup, other_upload).owner_id == bystander_id
    assert storage.get_audio_path(other_upload, "wav").is_file()
    assert "CANARY_FAILED_UPLOAD" not in caplog.text


def test_erasure_discards_artifact_from_late_stage_callback(
    db_session: Session, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = _user(db_session, "owner")
    meeting_id = _seed_meeting(db_session, storage, owner)
    client = _client(db_session, storage, owner)
    response = client.post(f"/api/v1/meetings/{meeting_id}/jobs", json={"from_stage": "summarize"})
    assert response.status_code == 202
    reached_callback = Event()
    continue_callback = Event()
    original = runner.run_job
    engine = db_session.get_bind()

    def run_with_barrier(spec, *, on_stage_done, **kwargs):
        def callback(stage, artifact):
            data = artifact.read_bytes()
            reached_callback.set()
            assert continue_callback.wait(timeout=7)
            # Worker ghi xong ngay sau khi DELETE đã dọn workdir.
            artifact.parent.mkdir(parents=True, exist_ok=True)
            artifact.write_bytes(data)
            on_stage_done(stage, artifact)

        return original(spec, on_stage_done=callback, **kwargs)

    def work() -> bool:
        with Session(engine) as db:
            return runner.run_worker_once(db, storage, backend="fake")

    monkeypatch.setattr(runner, "run_job", run_with_barrier)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(work)
        try:
            assert reached_callback.wait(timeout=7)
            assert client.delete(f"/api/v1/meetings/{meeting_id}").status_code == 204
        finally:
            continue_callback.set()
        assert future.result(timeout=7)

    assert db_session.get(Meeting, meeting_id) is None
    assert set(_counts(db_session, meeting_id).values()) == {0}
    assert not storage.has_meeting_artifacts(meeting_id)
    assert not storage.get_audio_dir(meeting_id).exists()


def test_erasure_recovers_after_database_failure_before_commit(
    db_session: Session, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = _user(db_session, "owner")
    bystander = _user(db_session, "bystander")
    erased = _seed_meeting(db_session, storage, owner)
    kept = _seed_meeting(db_session, storage, bystander, canary=False)
    client = _client(db_session, storage, owner, raise_server_exceptions=False)

    def fail_commit() -> None:
        assert not storage.get_audio_dir(erased).exists()
        assert not storage.has_meeting_artifacts(erased)
        db_session.execute(text("SELECT 1 / 0"))

    with monkeypatch.context() as patch:
        patch.setattr(db_session, "commit", fail_commit)
        response = client.delete(f"/api/v1/meetings/{erased}")
    assert response.status_code == 500
    db_session.rollback()
    assert db_session.get(Meeting, erased) is not None
    assert set(_counts(db_session, erased).values()) == {1}

    assert client.delete(f"/api/v1/meetings/{erased}").status_code == 204
    assert db_session.get(Meeting, erased) is None
    assert set(_counts(db_session, erased).values()) == {0}
    assert set(_counts(db_session, kept).values()) == {1}
    assert storage.get_audio_path(kept, "wav").is_file()
    assert storage.has_meeting_artifacts(kept)


def test_account_erasure_includes_upload_committed_during_cleanup(
    db_session: Session, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lượt ghi qua kết nối khác sau khi đã liệt kê phải được dọn trước phản hồi 204."""
    owner = _user(db_session, "owner")
    owner_id = owner.id
    first = _seed_meeting(db_session, storage, owner)
    late = []
    remove = storage.delete_meeting_files

    def interleave(mid: str) -> None:
        remove(mid)
        if mid == first:
            with Session(db_session.get_bind()) as upload:
                late.append(_seed_meeting(upload, storage, upload.get(User, owner_id)))

    monkeypatch.setattr(storage, "delete_meeting_files", interleave)
    with _client(db_session, storage, owner) as client:
        assert client.delete("/api/v1/auth/me").status_code == 204
    assert len(late) == 1
    assert db_session.get(User, owner_id) is None
    assert db_session.get(Meeting, late[0]) is None
    assert not storage.get_audio_dir(late[0]).exists()
    assert not storage.has_meeting_artifacts(late[0])


def test_account_erasure_retries_only_unfinished_batches(
    db_session: Session, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lỗi giữa lô thứ hai phải giữ đúng các key chưa dọn và dữ liệu còn lại."""
    owner = _user(db_session, "owner")
    uid = owner.id
    owned = sorted(_seed_meeting(db_session, storage, owner) for _ in range(5))
    remove = storage.delete_meeting_files

    def fail_fourth(mid: str) -> None:
        if mid == owned[3]:
            raise StorageError("Lỗi ghi đĩa tổng hợp")
        remove(mid)

    monkeypatch.setattr("app.services.erasure.service.CLEANUP_BATCH_SIZE", 2)
    with _client(db_session, storage, owner) as client:
        with monkeypatch.context() as patch:
            patch.setattr(storage, "delete_meeting_files", fail_fourth)
            assert client.delete("/api/v1/auth/me").status_code == 500
        keys = db_session.scalars(
            select(IdempotencyKey.response_body).where(IdempotencyKey.user_id == uid)
        )
        assert sorted(item["id"] for item in keys) == owned[3:]
        for mid in owned:
            assert storage.has_meeting_artifacts(mid) == (mid in owned[3:])
            assert (db_session.get(Meeting, mid) is not None) == (mid in owned[3:])
        assert client.delete("/api/v1/auth/me").status_code == 204
    assert not _canary_hits(db_session, storage)


def test_erase_long_history(db_session: Session, storage: LocalStorage):
    """Đo từ lúc gửi DELETE đến phản hồi, kiểm độc lập dữ liệu còn lại."""
    from time import perf_counter

    from sqlalchemy import event

    owner = _user(db_session, "owner")
    other = _user(db_session, "bystander")
    kept = _seed_meeting(db_session, storage, other, canary=False)
    owned = [_seed_meeting(db_session, storage, owner) for _ in range(100)]
    owner_id = owner.id
    client = _client(db_session, storage, owner)
    queries = 0

    def count(*args):
        nonlocal queries
        queries += 1

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count)
    try:
        start = perf_counter()
        response = client.delete("/api/v1/auth/me")
        elapsed = perf_counter() - start
    finally:
        event.remove(engine, "before_cursor_execute", count)
        client.close()
    assert response.status_code == 204
    db_session.expire_all()
    assert db_session.get(User, owner_id) is None
    for model in (Meeting, Job, IdempotencyKey):
        match = {
            Meeting: Meeting.id.in_(owned),
            Job: Job.meeting_id.in_(owned),
            IdempotencyKey: IdempotencyKey.user_id == owner_id,
        }[model]
        assert db_session.scalar(select(model).where(match).limit(1)) is None
    remaining = sum(
        (storage.base_dir / folder / key).exists()
        for folder in ("audio", "artifacts")
        for key in owned
    )
    assert remaining == 0
    assert set(_counts(db_session, kept).values()) == {1}
    assert (storage.base_dir / "audio" / kept).is_dir()
    assert storage.has_meeting_artifacts(kept)
    assert db_session.scalar(select(IdempotencyKey).where(IdempotencyKey.user_id == other.id))
    print(f"ERASURE meetings=100 elapsed_s={elapsed:.4f} queries={queries} remaining={remaining}")
    # Một lô 100 cuộc họp cần 14 câu lệnh ở lần đo đầu. Chừa biên cho kiểm tra phụ,
    # nhưng phải phát hiện nếu quay lại truy vấn theo từng cuộc họp.
    assert queries <= 30, queries


def test_delete_meeting_cascades_shares_on_postgres(
    db_session: Session, storage: LocalStorage
) -> None:
    """Xóa cuộc họp trên PostgreSQL kéo theo xóa mọi lượt chia sẻ của cuộc họp đó."""
    owner = _user(db_session, "owner")
    viewer = _user(db_session, "viewer")
    meeting_id = _seed_meeting(db_session, storage, owner)
    other_id = _seed_meeting(db_session, storage, owner, canary=False)
    group = Group(id=str(uuid.uuid4()), name="Nhóm nhận chia sẻ", owner_id=owner.id)
    db_session.add(group)
    db_session.flush()
    db_session.add_all(
        [
            GroupMember(group_id=group.id, user_id=owner.id),
            GroupMember(group_id=group.id, user_id=viewer.id),
            MeetingShare(meeting_id=meeting_id, group_id=group.id),
            MeetingShare(meeting_id=meeting_id, user_id=viewer.id),
            MeetingShare(meeting_id=other_id, group_id=group.id),
        ]
    )
    db_session.commit()

    res = _client(db_session, storage, owner).delete(f"/api/v1/meetings/{meeting_id}")
    assert res.status_code == 204, res.text

    db_session.expire_all()
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.meeting_id == meeting_id)) is None
    )
    # Nhóm và lượt chia sẻ của cuộc họp khác vẫn nguyên vẹn.
    assert db_session.get(Group, group.id) is not None
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.meeting_id == other_id))
        is not None
    )


def test_delete_account_transfers_or_deletes_groups_and_clears_shares_postgres(
    db_session: Session, storage: LocalStorage
) -> None:
    """Xóa tài khoản chuyển chủ nhóm cho người vào sớm nhất, xóa nhóm rỗng và hết hàng trỏ tới."""
    departing = _user(db_session, "owner")
    earliest = _user(db_session, "earliest")
    later = _user(db_session, "later")
    other_owner = _user(db_session, "other-owner")

    departing_id = departing.id
    earliest_id = earliest.id
    later_id = later.id

    departing_meeting = _seed_meeting(db_session, storage, departing)
    other_meeting = _seed_meeting(db_session, storage, other_owner, canary=False)

    t0 = datetime(2026, 12, 1, 8, 0, 0, tzinfo=UTC)
    # 1. Nhóm có thành viên khác -> phải sống và chuyển chủ cho `earliest`
    shared_group = Group(id=str(uuid.uuid4()), name="Nhóm còn người", owner_id=departing_id)
    # 2. Nhóm chỉ có một mình `departing` -> phải bị xóa
    solo_group = Group(id=str(uuid.uuid4()), name=f"Nhóm rỗng {CANARY}", owner_id=departing_id)
    # 3. Nhóm của người khác mà `departing` là thành viên -> nhóm giữ nguyên chủ
    other_group = Group(id=str(uuid.uuid4()), name="Nhóm người khác", owner_id=other_owner.id)
    db_session.add_all([shared_group, solo_group, other_group])
    db_session.flush()

    shared_group_id = shared_group.id
    solo_group_id = solo_group.id
    other_group_id = other_group.id

    db_session.add_all(
        [
            GroupMember(group_id=shared_group_id, user_id=departing_id, joined_at=t0),
            GroupMember(
                group_id=shared_group_id, user_id=later_id, joined_at=t0 + timedelta(hours=2)
            ),
            GroupMember(
                group_id=shared_group_id, user_id=earliest_id, joined_at=t0 + timedelta(hours=1)
            ),
            GroupMember(group_id=solo_group_id, user_id=departing_id, joined_at=t0),
            GroupMember(group_id=other_group_id, user_id=other_owner.id, joined_at=t0),
            GroupMember(
                group_id=other_group_id, user_id=departing_id, joined_at=t0 + timedelta(minutes=5)
            ),
            # Lượt chia sẻ của cuộc họp bị xóa -> mất theo meeting
            MeetingShare(meeting_id=departing_meeting, group_id=shared_group_id),
            MeetingShare(meeting_id=departing_meeting, user_id=earliest_id),
            # Lượt chia sẻ trực tiếp cho `departing` -> mất theo user
            MeetingShare(meeting_id=other_meeting, user_id=departing_id),
            # Lượt chia sẻ cuộc họp của người khác cho nhóm còn người -> giữ nguyên
            MeetingShare(meeting_id=other_meeting, group_id=shared_group_id),
            # Lượt chia sẻ cuộc họp của người khác cho nhóm rỗng -> mất theo solo_group
            MeetingShare(meeting_id=other_meeting, group_id=solo_group_id),
        ]
    )
    db_session.commit()

    res = _client(db_session, storage, departing).delete("/api/v1/auth/me")
    assert res.status_code == 204, res.text

    db_session.expire_all()
    assert db_session.get(User, departing_id) is None

    # Không còn hàng nào trỏ tới `departing` ở cả ba bảng mới
    assert db_session.scalar(select(Group).where(Group.owner_id == departing_id)) is None
    assert db_session.scalar(select(GroupMember).where(GroupMember.user_id == departing_id)) is None
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.user_id == departing_id)) is None
    )

    # Nhóm còn thành viên vẫn sống và `earliest` là chủ mới
    kept_group = db_session.get(Group, shared_group_id)
    assert kept_group is not None
    assert kept_group.owner_id == earliest_id
    remaining_members = set(
        db_session.scalars(
            select(GroupMember.user_id).where(GroupMember.group_id == shared_group_id)
        )
    )
    assert remaining_members == {earliest_id, later_id}

    # Nhóm rỗng bị xóa cùng lượt chia sẻ cho nhóm đó
    assert db_session.get(Group, solo_group_id) is None
    assert (
        db_session.scalar(select(MeetingShare).where(MeetingShare.group_id == solo_group_id))
        is None
    )

    # Nhóm người khác và lượt chia sẻ cuộc họp của người khác vào nhóm còn người vẫn nguyên vẹn
    assert db_session.get(Group, other_group_id).owner_id == other_owner.id
    assert (
        db_session.scalar(
            select(MeetingShare).where(
                MeetingShare.meeting_id == other_meeting,
                MeetingShare.group_id == shared_group_id,
            )
        )
        is not None
    )
    assert _canary_hits(db_session, storage) == []
