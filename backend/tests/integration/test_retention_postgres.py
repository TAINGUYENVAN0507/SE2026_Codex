"""Kiểm thử truy vấn retention trên PostgreSQL đã migrate (BE-14)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.db.models.failed_upload import FailedUploadCleanup
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.services.retention import run_retention_cleanup
from app.services.storage import LocalStorage, StorageError

pytestmark = pytest.mark.pg_concurrent


def test_retention_loads_only_expired_inactive_meetings(db_session: Session, tmp_path) -> None:
    now = datetime(2026, 12, 8, tzinfo=UTC)
    owner = User(
        id=str(uuid.uuid4()),
        email="retention-postgres@example.com",
        display_name="Kiểm thử",
        password_hash="test",
    )
    db_session.add(owner)
    db_session.flush()

    candidate_id = str(uuid.uuid4())
    for index, status in enumerate(("queued", "running", "retry_scheduled", None, *([None] * 50))):
        meeting_id = candidate_id if index == 3 else str(uuid.uuid4())
        db_session.add(
            Meeting(
                id=meeting_id,
                owner_id=owner.id,
                title="Cuộc họp mẫu",
                retention_until=now + timedelta(days=1 if index > 3 else -1),
                audio_path=f"audio/{meeting_id}/original.wav",
            )
        )
        if status:
            db_session.add(Job(id=str(uuid.uuid4()), meeting_id=meeting_id, status=status))
    db_session.commit()
    db_session.expunge_all()

    loaded = []

    def collect(_session, item) -> None:
        loaded.append(item)

    event.listen(db_session, "loaded_as_persistent", collect)
    result = run_retention_cleanup(db_session, LocalStorage(tmp_path), now=now, dry_run=True)

    assert result.audio_expired_meetings == 1
    assert len(loaded) == 1
    assert isinstance(loaded[0], Meeting)
    assert loaded[0].id == candidate_id


def test_retention_visits_each_batch_even_after_an_io_failure(
    db_session: Session, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.retention.CLEANUP_BATCH_SIZE", 2)
    now = datetime(2026, 12, 8, tzinfo=UTC)
    owner = User(email="retention-batch@example.com", display_name="Mẫu", password_hash="test")
    db_session.add(owner)
    db_session.flush()
    storage = LocalStorage(tmp_path)
    ids = sorted(str(uuid.uuid4()) for _ in range(5))
    for meeting_id in ids:
        saved = storage.save_upload(meeting_id, "wav", b"sample")
        db_session.add(
            Meeting(
                id=meeting_id,
                owner_id=owner.id,
                title="Mẫu",
                audio_path=saved.path,
                retention_until=now - timedelta(days=1),
            )
        )
    db_session.commit()
    delete = storage.delete_meeting_files
    visited = []

    def fail_once_per_pass(meeting_id: str) -> None:
        visited.append(meeting_id)
        if meeting_id == ids[0]:
            raise StorageError("Lỗi I/O giả")
        delete(meeting_id)

    monkeypatch.setattr(storage, "delete_meeting_files", fail_once_per_pass)
    result = run_retention_cleanup(db_session, storage, now=now)
    assert visited == ids
    assert (result.audio_expired_meetings, result.file_cleanup_failures) == (4, 1)
    assert storage.get_audio_path(ids[0], "wav").exists()
    assert all(not storage.get_audio_path(key, "wav").exists() for key in ids[1:])


def test_retention_skips_failed_upload_locked_by_another_session(
    db_session: Session, tmp_path
) -> None:
    storage = LocalStorage(tmp_path)
    locked_id, free_id = sorted(str(uuid.uuid4()) for _ in range(2))
    for meeting_id in (locked_id, free_id):
        storage.save_upload(meeting_id, "wav", b"sample")
        db_session.add(FailedUploadCleanup(meeting_id=meeting_id))
    db_session.commit()

    with Session(db_session.get_bind()) as other_session:
        other_session.scalar(
            select(FailedUploadCleanup)
            .where(FailedUploadCleanup.meeting_id == locked_id)
            .with_for_update()
        )
        result = run_retention_cleanup(db_session, storage)
        assert (result.failed_uploads_cleaned, result.file_cleanup_failures) == (1, 0)
        assert storage.get_audio_path(locked_id, "wav").is_file()
        assert not storage.get_audio_dir(free_id).exists()
        assert db_session.get(FailedUploadCleanup, free_id) is None

    result = run_retention_cleanup(db_session, storage)
    assert result.failed_uploads_cleaned == 1
    assert db_session.get(FailedUploadCleanup, locked_id) is None
    assert not storage.get_audio_dir(locked_id).exists()


def test_retention_preserves_audio_when_the_upload_commit_succeeded(
    db_session: Session, tmp_path
) -> None:
    storage = LocalStorage(tmp_path)
    meeting_id = str(uuid.uuid4())
    saved = storage.save_upload(meeting_id, "wav", b"sample")
    owner = User(email="cleanup-commit@example.com", display_name="Mẫu", password_hash="test")
    db_session.add(owner)
    db_session.flush()
    db_session.add(Meeting(id=meeting_id, owner_id=owner.id, title="Mẫu", audio_path=saved.path))
    db_session.add(FailedUploadCleanup(meeting_id=meeting_id, owner_id=owner.id))
    db_session.commit()

    result = run_retention_cleanup(db_session, storage)
    assert (result.failed_uploads_cleaned, result.file_cleanup_failures) == (0, 0)
    assert db_session.get(FailedUploadCleanup, meeting_id) is None
    assert storage.get_audio_path(meeting_id, "wav").read_bytes() == b"sample"
