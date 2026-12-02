"""Job chạy lại đang chờ: tóm tắt báo `pending`, bản sửa không bị ghi đè (BE-10, BE-16).

C review #90 ngày 2026-12-01 trên PostgreSQL 16:
- `main` `176d1c0`: cuộc họp `partial` nhận job tóm tắt mới thì `GET /summary` trả `pending`,
  giao diện poll đến khi có tóm tắt. Với #90 (giữ `partial` khi nhận job) API trả `failed`,
  nút "Tạo lại tóm tắt" hiện lại và tóm tắt mới không tự hiện. Ca bảo vệ dưới đây xanh trên
  `main` và phải còn xanh sau khi B sửa #90.
- Có từ trước trên `main`: job chạy lại từ `asr` đang chờ mà `PATCH` đoạn thoại hoặc tên người nói
  vẫn trả 200, rồi worker ghi transcript mới và bản sửa mất. Đánh `xfail` strict, giao B.
"""

import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from time import sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.edit_event import EditEvent
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.services.storage import get_storage
from app.services.storage.local import LocalStorage
from app.worker.runner import run_worker_once


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(base_dir=tmp_path)


@pytest.fixture
def make_client(db_session: Session, storage: LocalStorage) -> Generator[object, None, None]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_storage] = lambda: storage

    def _make(user: User) -> TestClient:
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app, raise_server_exceptions=False)

    yield _make
    app.dependency_overrides.clear()


def _meeting_with_transcript(
    db: Session, storage: LocalStorage, status: str, last_job: str
) -> tuple[User, Meeting, Speaker, Segment]:
    """Cuộc họp có audio còn hạn, hai đoạn thoại và một job trước đó đã kết thúc."""
    user = User(
        id=str(uuid.uuid4()),
        email=f"inflight-{uuid.uuid4().hex[:8]}@example.com",
        display_name="Rerun",
        password_hash="x",
    )
    db.add(user)
    db.commit()
    meeting_id = str(uuid.uuid4())
    meeting = Meeting(
        id=meeting_id,
        owner_id=user.id,
        title="Họp đã có transcript",
        source="upload",
        status=status,
        audio_path=storage.save_upload(meeting_id, "wav", b"RIFF\x00\x00\x00\x00WAVEfmt ").path,
        retention_until=datetime.now(UTC) + timedelta(days=30),
        version=1,
    )
    speaker = Speaker(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        label="SPEAKER_00",
        default_name="Người nói 1",
        display_name="Người nói 1",
        version=1,
    )
    db.add_all([meeting, speaker])
    db.commit()
    db.add(
        Job(
            id=str(uuid.uuid4()),
            meeting_id=meeting_id,
            status=last_job,
            stage="summarize",
            stage_status={},
            progress=1.0,
            attempt=1,
            max_attempts=3,
            error_code="LLM_REQUEST_INVALID" if last_job == "failed" else None,
        )
    )
    segments = [
        Segment(
            id=str(uuid.uuid4()),
            meeting_id=meeting_id,
            speaker_id=speaker.id,
            idx=idx,
            start_sec=float(idx),
            end_sec=float(idx) + 1.0,
            text=text,
            ai_text=text,
            ai_speaker_id=speaker.id,
            version=1,
        )
        for idx, text in enumerate(["xin chào cả nhóm", "bắt đầu họp nhé"])
    ]
    db.add_all(segments)
    db.commit()
    return user, meeting, speaker, segments[0]


def test_summary_retry_on_a_partial_meeting_stays_pending_until_the_job_ends(
    db_session: Session, storage: LocalStorage, make_client
) -> None:
    """Ca bảo vệ: xanh trên `main` `176d1c0`, đỏ trên #90 head `dd7bcd8` (`failed`)."""
    user, meeting, _, _ = _meeting_with_transcript(db_session, storage, "partial", "failed")
    client = make_client(user)
    base = f"/api/v1/meetings/{meeting.id}"

    accepted = client.post(f"{base}/jobs", json={"from_stage": "summarize"})
    assert accepted.status_code == 202, accepted.text[:300]
    # Giao diện chỉ poll tóm tắt khi `pending`; `failed` làm nút "Tạo lại tóm tắt" hiện lại.
    while_queued = client.get(f"{base}/summary").json()["status"]

    assert run_worker_once(db_session, storage=storage, worker_id="inflight", backend="fake")
    finished = client.get(f"{base}/summary").json()["status"]
    transcript = client.get(f"{base}/transcript").json()

    assert (while_queued, finished) == ("pending", "ready")
    assert len(transcript["segments"]) == 2


@pytest.mark.parametrize("edit", ["segment-text", "speaker-name"])
def test_an_edit_while_a_transcript_rerun_is_queued_is_refused(
    db_session: Session, storage: LocalStorage, make_client, edit: str
) -> None:
    """Job từ `asr` sẽ ghi transcript mới: sửa lúc này phải bị từ chối thay vì mất sau đó."""
    user, meeting, speaker, segment = _meeting_with_transcript(
        db_session, storage, "ready", "succeeded"
    )
    client = make_client(user)
    base = f"/api/v1/meetings/{meeting.id}"
    accepted = client.post(f"{base}/jobs", json={"from_stage": "asr"})
    assert accepted.status_code == 202, accepted.text[:300]

    if edit == "segment-text":
        edited = client.patch(
            f"{base}/segments/{segment.id}", json={"text": "bản sửa của người dùng", "version": 1}
        )
    else:
        edited = client.patch(
            f"{base}/speakers/{speaker.id}", json={"display_name": "Chị Lan", "version": 1}
        )
    code = edited.json().get("error", {}).get("code")
    assert (edited.status_code, code) == (409, "JOB_ALREADY_ACTIVE"), edited.text[:300]
    assert (
        db_session.scalars(select(EditEvent.id).where(EditEvent.meeting_id == meeting.id)).all()
        == []
    )
    db_session.expire_all()
    assert db_session.get(Segment, segment.id).version == 1
    assert db_session.get(Speaker, speaker.id).version == 1
    assert run_worker_once(db_session, storage=storage, worker_id="inflight", backend="fake")
    db_session.expire_all()
    texts = db_session.scalars(select(Segment.text).where(Segment.meeting_id == meeting.id)).all()
    names = db_session.scalars(
        select(Speaker.display_name).where(Speaker.meeting_id == meeting.id)
    ).all()

    # Hôm nay trên `main`: 200, rồi worker thay toàn bộ đoạn thoại và người nói, bản sửa mất.
    assert "bản sửa của người dùng" not in texts and "Chị Lan" not in names


def test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock(
    db_session: Session, storage: LocalStorage, monkeypatch
) -> None:
    """Kết nối riêng buộc job đợi transaction sửa rồi phải thấy bản sửa đã commit."""
    user, meeting, _, segment = _meeting_with_transcript(db_session, storage, "ready", "succeeded")
    engine = db_session.get_bind()

    def make_isolated_client() -> TestClient:
        app = create_app()

        def get_independent_session():
            session = Session(engine)
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = get_independent_session
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_storage] = lambda: storage
        return TestClient(app, raise_server_exceptions=False)

    edit_checked = Event()
    allow_edit_commit = Event()
    from app.api.v1 import segments as segment_routes

    record_edit = segment_routes.record_edit

    def pause_after_edit(*args, **kwargs):
        result = record_edit(*args, **kwargs)
        edit_checked.set()
        if not allow_edit_commit.wait(timeout=10):
            raise TimeoutError("Không nhận được tín hiệu cho phép commit bản sửa.")
        return result

    monkeypatch.setattr(segment_routes, "record_edit", pause_after_edit)
    edit_client = make_isolated_client()
    rerun_client = make_isolated_client()
    base = f"/api/v1/meetings/{meeting.id}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            edit_future = pool.submit(
                edit_client.patch,
                f"{base}/segments/{segment.id}",
                json={"text": "bản sửa đã được khóa", "version": 1},
            )
            assert edit_checked.wait(timeout=5), "Request sửa không tới bước ghi audit."
            rerun_future = pool.submit(
                rerun_client.post, f"{base}/jobs", json={"from_stage": "asr"}
            )
            sleep(0.2)
            assert not rerun_future.done(), "Request chạy lại không đợi khóa cuộc họp."
            allow_edit_commit.set()
            edited = edit_future.result(timeout=5)
            rerun = rerun_future.result(timeout=5)
        finally:
            allow_edit_commit.set()
            edit_client.close()
            rerun_client.close()

    assert edited.status_code == 200, edited.text[:300]
    assert rerun.status_code == 409, rerun.text[:300]
    assert rerun.json()["error"]["code"] == "HAS_USER_EDITS"


def test_summary_rerun_does_not_block_transcript_edit(
    db_session: Session, storage: LocalStorage, make_client
) -> None:
    """Job chỉ tạo lại tóm tắt không ghi đè transcript nên vẫn cho phép sửa."""
    user, meeting, _, segment = _meeting_with_transcript(db_session, storage, "partial", "failed")
    client = make_client(user)
    base = f"/api/v1/meetings/{meeting.id}"
    assert client.post(f"{base}/jobs", json={"from_stage": "summarize"}).status_code == 202
    edited = client.patch(
        f"{base}/segments/{segment.id}", json={"text": "bản sửa hợp lệ", "version": 1}
    )
    assert edited.status_code == 200, edited.text[:300]


@pytest.mark.parametrize("from_stage", [None, "asr"])
def test_a_full_rerun_of_a_partial_meeting_keeps_the_summary_pending(
    db_session: Session, storage: LocalStorage, make_client, from_stage: str | None
) -> None:
    user, meeting, _, _ = _meeting_with_transcript(db_session, storage, "partial", "failed")
    client = make_client(user)
    base = f"/api/v1/meetings/{meeting.id}"

    accepted = client.post(f"{base}/jobs", json={"from_stage": from_stage})
    assert accepted.status_code == 202, accepted.text[:300]
    while_queued = client.get(f"{base}/summary").json()["status"]
    assert run_worker_once(db_session, storage=storage, worker_id="inflight", backend="fake")
    finished = client.get(f"{base}/summary").json()["status"]

    # Hôm nay: ("failed", "ready").
    assert (while_queued, finished) == ("pending", "ready")
