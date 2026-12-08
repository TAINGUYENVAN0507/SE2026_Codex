"""Kiểm thử truy vấn retention trên PostgreSQL đã migrate (BE-14)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.services.retention import run_retention_cleanup
from app.services.storage import LocalStorage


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
