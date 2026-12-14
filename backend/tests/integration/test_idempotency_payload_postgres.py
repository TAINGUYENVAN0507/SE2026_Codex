"""Cùng `Idempotency-Key` với nội dung khác phải bị từ chối, không phát lại response cũ (RT-10).

Trên PostgreSQL ngày 2026-11-30: `IdempotencyService` tìm bản ghi chỉ theo (user, key, endpoint),
không lưu dấu của nội dung request. Gửi lại cùng key với tiêu đề khác, file audio khác hoặc
`from_stage` khác thì API trả lại đúng response cũ (201 hoặc 202, kèm `Idempotent-Replayed`).
Client tưởng yêu cầu mới đã được nhận, trong khi không có gì được tạo; với `POST /jobs`, job
chạy lại từ `asr` bị thay bằng job tóm tắt của lần trước.

Giao diện đổi key khi nội dung đổi (`useIdempotencyKey`), nên lỗi này chỉ lộ với client API
khác hoặc client giữ key quá lâu.
"""

import io
import uuid
import wave
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.services.storage import get_storage
from app.services.storage.local import LocalStorage

pytestmark = pytest.mark.pg_concurrent


def _wav(frames: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0" * (2 * frames))
    return buf.getvalue()


@pytest.fixture
def user(db_session: Session) -> User:
    u = User(
        id=str(uuid.uuid4()),
        email="idem-payload@example.com",
        display_name="Idem",
        password_hash="x",
    )
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(base_dir=tmp_path)


@pytest.fixture
def client(
    db_session: Session, user: User, storage: LocalStorage
) -> Generator[TestClient, None, None]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def _create(c: TestClient, key: str, title: str = "Họp A", audio: bytes | None = None):
    return c.post(
        "/api/v1/meetings",
        data={"consent_confirmed": "true", "title": title},
        files={"file": ("a.wav", audio or _wav(), "audio/wav")},
        headers={"Idempotency-Key": key},
    )


def _meetings(db: Session) -> int:
    return db.execute(select(func.count()).select_from(Meeting)).scalar_one()


def test_same_key_and_same_upload_replays_the_first_meeting(
    client: TestClient, db_session: Session
) -> None:
    """Ca bảo vệ: thử lại đúng nội dung thì nhận lại cuộc họp cũ, không tạo thêm."""
    key = str(uuid.uuid4())
    first = _create(client, key)
    again = _create(client, key)
    assert (first.status_code, again.status_code) == (201, 201), again.text[:300]
    assert again.headers.get("Idempotent-Replayed") == "true"
    assert again.json()["meeting"]["id"] == first.json()["meeting"]["id"]
    assert _meetings(db_session) == 1


def test_upload_session_loss_releases_reservation(
    db_session: Session, user: User, storage: LocalStorage, monkeypatch, client: TestClient
) -> None:
    """Mất phiên trước khi lưu file không được giữ key đã đặt trước."""
    from fastapi import UploadFile

    from app.services.meetings.upload import handle_meeting_upload

    class Interrupted(BaseException):
        pass

    def disconnect(**kwargs):
        raise Interrupted

    key = str(uuid.uuid4())
    with monkeypatch.context() as patch, Session(db_session.get_bind()) as session:
        patch.setattr(storage, "save_upload", disconnect)
        with pytest.raises(Interrupted):
            handle_meeting_upload(
                session,
                storage,
                UploadFile(io.BytesIO(_wav()), filename="a.wav"),
                user.id,
                key,
                title="Họp A",
                probe=disconnect,
            )
    assert _create(client, key).status_code == 201
    assert _meetings(db_session) == 1


def test_commit_ack_loss_keeps_successful_upload(
    db_session: Session, client: TestClient, storage: LocalStorage, monkeypatch
) -> None:
    """Mất phản hồi COMMIT không được xóa file đã có meeting hợp lệ."""
    key = str(uuid.uuid4())
    commit = db_session.commit

    def lose_ack():
        commit()
        if _meetings(db_session):
            raise RuntimeError("Mất xác nhận sau khi ghi")

    with monkeypatch.context() as patch:
        patch.setattr(db_session, "commit", lose_ack)
        assert _create(client, key).status_code == 500
    replay = _create(client, key)
    assert replay.status_code == 201 and replay.headers.get("Idempotent-Replayed") == "true"
    assert _meetings(db_session) == 1
    assert storage.get_audio_path(replay.json()["meeting"]["id"], "wav").read_bytes() == _wav()


@pytest.mark.parametrize("failure", ["storage", "too-large", "probe", "commit"])
def test_upload_failure_cleans_files_and_allows_the_same_key_again(
    client: TestClient, db_session: Session, storage: LocalStorage, monkeypatch, failure: str
) -> None:
    """Ép lỗi sau khi ghi file, rồi gửi đúng key và nội dung để kiểm chứng phục hồi RT-10."""
    from app.db.models.idempotency import IdempotencyKey

    key, audio = str(uuid.uuid4()), _wav()
    with monkeypatch.context() as failing:
        if failure in ("storage", "too-large"):
            save_upload = storage.save_upload

            def save_then_fail(*args, **kwargs):
                save_upload(*args, **kwargs)
                if failure == "too-large":
                    from app.services.storage.local import FileTooLargeError

                    raise FileTooLargeError("File tổng hợp vượt giới hạn")
                raise OSError("Lỗi lưu trữ tổng hợp")

            failing.setattr(storage, "save_upload", save_then_fail)
        elif failure == "probe":

            def probe_failure(**kwargs):
                raise RuntimeError("Lỗi probe tổng hợp")

            failing.setattr("app.api.v1.meetings.probe_audio", probe_failure)
        else:
            commit = db_session.commit
            calls = 0

            def fail_first_commit():
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise RuntimeError("Lỗi commit tổng hợp")
                return commit()

            failing.setattr(db_session, "commit", fail_first_commit)
        response = _create(client, key, audio=audio)
    expected_status = {"too-large": 413, "probe": 422}.get(failure, 500)
    assert response.status_code == expected_status, response.text
    audio_root = storage.base_dir / "audio"
    assert not audio_root.exists() or list(audio_root.iterdir()) == []
    assert _meetings(db_session) == 0
    assert (
        db_session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.key == key, IdempotencyKey.status == "processing"
            )
        )
        is None
    )
    retried = _create(client, key, audio=audio)
    assert retried.status_code == 201, retried.text
    assert _meetings(db_session) == 1
    replayed = _create(client, key, audio=audio)
    assert replayed.status_code == 201
    assert replayed.json()["meeting"]["id"] == retried.json()["meeting"]["id"]


@pytest.mark.parametrize(
    "second",
    [
        pytest.param({"title": "Họp B"}, id="other-title"),
        pytest.param({"audio": _wav(frames=32000)}, id="other-audio"),
    ],
)
def test_same_key_with_another_upload_answers_422(
    client: TestClient, db_session: Session, second: dict
) -> None:
    key = str(uuid.uuid4())
    assert _create(client, key).status_code == 201
    r = _create(client, key, **second)
    assert r.status_code == 422, f"{r.status_code} replayed={r.headers.get('Idempotent-Replayed')}"
    assert r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert _meetings(db_session) == 1


def test_same_key_with_another_from_stage_answers_422(
    client: TestClient, db_session: Session, user: User, storage: LocalStorage
) -> None:
    meeting_id = str(uuid.uuid4())
    saved = storage.save_upload(meeting_id, "wav", _wav())
    db_session.add(
        Meeting(
            id=meeting_id,
            owner_id=user.id,
            title="Họp đã xử lý",
            source="upload",
            status="ready",
            audio_path=saved.path,
            retention_until=datetime.now(UTC) + timedelta(days=14),
            version=1,
        )
    )
    db_session.commit()
    key = str(uuid.uuid4())
    url = f"/api/v1/meetings/{meeting_id}/jobs"
    first = client.post(url, json={"from_stage": "summarize"}, headers={"Idempotency-Key": key})
    assert first.status_code == 202, first.text[:300]
    # Job trước kết thúc lỗi để lần gửi sau không vướng JOB_ALREADY_ACTIVE.
    db_session.get(Job, first.json()["id"]).status = "failed"
    db_session.commit()

    r = client.post(url, json={"from_stage": "asr"}, headers={"Idempotency-Key": key})
    assert r.status_code == 422, (
        f"{r.status_code} replayed={r.headers.get('Idempotent-Replayed')} "
        f"from_stage={r.json().get('from_stage')}"
    )
    assert r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_same_key_with_another_filename_and_no_title_answers_422(
    client: TestClient, db_session: Session
) -> None:
    key = str(uuid.uuid4())
    audio = _wav()

    def send(name: str):
        return client.post(
            "/api/v1/meetings",
            data={"consent_confirmed": "true"},
            files={"file": (name, audio, "audio/wav")},
            headers={"Idempotency-Key": key},
        )

    first = send("hop-thu-hai.wav")
    assert first.status_code == 201, first.text[:300]
    assert first.json()["meeting"]["title"] == "hop-thu-hai.wav"
    r = send("hop-thu-ba.wav")
    # Tên file mặc định là tiêu đề, nên tên khác tạo ra dấu nội dung khác.
    assert r.status_code == 422, f"{r.status_code} replayed={r.headers.get('Idempotent-Replayed')}"
    assert r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert _meetings(db_session) == 1


def test_concurrent_retry_replays_one_committed_job(
    db_session: Session, user: User, storage: LocalStorage
) -> None:
    """Hai request cùng key phải nhận cùng một job, duy nhất một phản hồi phát lại."""
    mid = str(uuid.uuid4())
    db_session.add(Meeting(id=mid, owner_id=user.id, title="Test", status="failed"))
    db_session.commit()
    uid = user.id
    engine = db_session.get_bind()
    key = str(uuid.uuid4())
    barrier = Barrier(2)

    def request():
        with Session(engine) as session:
            app = create_app()
            owner = session.get(User, uid)
            app.dependency_overrides[get_db] = lambda: session
            app.dependency_overrides[get_current_user] = lambda: owner
            app.dependency_overrides[get_storage] = lambda: storage
            with TestClient(app) as client:
                barrier.wait(timeout=5)
                return client.post(
                    f"/api/v1/meetings/{mid}/jobs",
                    json={"from_stage": "summarize"},
                    headers={"Idempotency-Key": key},
                )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(request) for _ in range(2)]
        responses = [f.result(timeout=15) for f in futures]
    assert all(r.status_code == 202 for r in responses)
    assert responses[0].json() == responses[1].json()
    assert sum(r.headers.get("Idempotent-Replayed") == "true" for r in responses) == 1
    jobs = db_session.scalars(select(Job.id).where(Job.meeting_id == mid)).all()
    assert jobs == [responses[0].json()["id"]]


def test_concurrent_same_key_with_different_titles_returns_201_and_422(
    db_session: Session,
    user: User,
    storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Hai kết nối cùng chèn key nhưng payload khác phải có đúng một cuộc họp và một lỗi 422."""
    from sqlalchemy.orm import Session as SQLAlchemySession

    from app.db.models.idempotency import IdempotencyKey

    engine = db_session.get_bind()
    app = create_app()

    def get_independent_session():
        session = SQLAlchemySession(engine)
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = get_independent_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_storage] = lambda: storage
    clients = [TestClient(app, raise_server_exceptions=False) for _ in range(2)]

    original_flush = SQLAlchemySession.flush
    both_inserting = Barrier(2)

    def synchronized_flush(session, objects=None):
        if any(isinstance(item, IdempotencyKey) for item in session.new):
            both_inserting.wait(timeout=5)
        return original_flush(session, objects)

    monkeypatch.setattr(SQLAlchemySession, "flush", synchronized_flush)
    key = str(uuid.uuid4())
    audio = _wav()

    def send(client: TestClient, title: str):
        return client.post(
            "/api/v1/meetings",
            data={"consent_confirmed": "true", "title": title},
            files={"file": ("shared.wav", audio, "audio/wav")},
            headers={"Idempotency-Key": key},
        )

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(send, clients[0], "Họp A")
            second = pool.submit(send, clients[1], "Họp B")
            responses = [first.result(timeout=15), second.result(timeout=15)]
    finally:
        for client in clients:
            client.close()
        app.dependency_overrides.clear()

    assert sorted(response.status_code for response in responses) == [201, 422]
    rejected = next(response for response in responses if response.status_code == 422)
    assert rejected.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert _meetings(db_session) == 1
