"""Kiểm thử API tải lên cuộc họp POST /meetings (BE-04)."""

import asyncio
import io
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import Receive, Scope, Send

from app.api.deps import get_current_user
from app.core.admission import AdmissionControlMiddleware
from app.core.config import get_settings
from app.core.errors import APIError
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.ai_output import AIOutput
from app.db.models.failed_upload import FailedUploadCleanup
from app.db.models.idempotency import IdempotencyKey
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.services.audio_validator import AudioProbeResult, probe_audio
from app.services.meetings.upload import handle_meeting_upload
from app.services.retention import run_retention_cleanup
from app.services.storage import LocalStorage, StorageError, get_storage
from app.services.storage.base import FileTooLargeError


@pytest.fixture
def test_storage(tmp_path: Path) -> LocalStorage:
    """Tạo storage cục bộ trong thư mục tạm."""
    return LocalStorage(base_dir=tmp_path)


@pytest.fixture
def test_db() -> Generator[Session, None, None]:
    """Tạo database in-memory cho kiểm thử upload meeting."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [
        User.__table__,
        Meeting.__table__,
        Summary.__table__,
        Job.__table__,
        AIOutput.__table__,
        IdempotencyKey.__table__,
        FailedUploadCleanup.__table__,
        Speaker.__table__,
        Segment.__table__,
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
def auth_user(test_db: Session) -> User:
    """Tạo người dùng mẫu trong DB."""
    user = User(
        id=str(uuid.uuid4()),
        email="test_upload@example.com",
        display_name="Người Upload",
        password_hash="argon2_fake_hash",
    )
    test_db.add(user)
    test_db.commit()
    return user


@pytest.fixture
def client(
    test_db: Session,
    test_storage: LocalStorage,
    auth_user: User,
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient với user đăng nhập và storage tạm."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield test_db

    def _override_get_storage() -> LocalStorage:
        return test_storage

    def _override_current_user() -> User:
        return auth_user

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_storage] = _override_get_storage
    app.dependency_overrides[get_current_user] = _override_current_user

    token = create_access_token(auth_user.id)
    with TestClient(app, cookies={"session_token": token}) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def mock_probe_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    """Luôn mock probe_audio: test kiểm xử lý upload; ffprobe thật ở test_ffprobe_real.py."""

    def _mock_probe(file_path, timeout_sec=10.0, ffprobe_bin=None):
        return AudioProbeResult(
            duration_sec=120.5,
            format_name="wav",
            sample_rate=16000,
            channels=1,
        )

    monkeypatch.setattr("app.api.v1.meetings.probe_audio", _mock_probe)


def test_upload_meeting_success(
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    auth_user: User,
) -> None:
    """Tải lên meeting thành công tạo Meeting + Job trong 1 transaction và lưu file."""
    fake_audio = io.BytesIO(b"RIFF" + b"\x00" * 100)
    files = {"file": ("sprint_meeting.wav", fake_audio, "audio/wav")}
    data = {
        "title": "Họp Sprint Tuần 42",
        "consent_confirmed": "true",
        "num_speakers": "3",
        "meeting_date": "2026-10-23",
    }
    idem_key = str(uuid.uuid4())
    headers = {"Idempotency-Key": idem_key}

    response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert response.status_code == 201, response.text
    res_data = response.json()

    # Kiểm tra cấu trúc response
    assert "meeting" in res_data
    assert "job" in res_data
    meeting_info = res_data["meeting"]
    job_info = res_data["job"]

    assert meeting_info["title"] == "Họp Sprint Tuần 42"
    assert meeting_info["status"] == "queued"
    assert meeting_info["audio"]["available"] is True
    assert job_info["status"] == "queued"
    assert job_info["meeting_id"] == meeting_info["id"]

    # Kiểm tra DB
    meeting_db = test_db.execute(
        select(Meeting).where(Meeting.id == meeting_info["id"])
    ).scalar_one_or_none()
    assert meeting_db is not None
    assert meeting_db.owner_id == auth_user.id
    assert meeting_db.duration_sec == 120.5

    job_db = test_db.execute(
        select(Job).where(Job.meeting_id == meeting_info["id"])
    ).scalar_one_or_none()
    assert job_db is not None
    assert job_db.id == job_info["id"]

    # Kiểm tra file trên đĩa
    audio_path = test_storage.get_audio_path(meeting_info["id"], "wav")
    assert audio_path.is_file()


def test_upload_meeting_missing_idempotency_key_400(client: TestClient) -> None:
    """Thiếu header Idempotency-Key phải trả về 400 IDEMPOTENCY_KEY_REQUIRED."""
    fake_audio = io.BytesIO(b"RIFF" + b"\x00" * 100)
    files = {"file": ("test.wav", fake_audio, "audio/wav")}
    data = {"consent_confirmed": "true"}

    response = client.post("/api/v1/meetings", data=data, files=files)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_upload_meeting_without_consent_422(client: TestClient) -> None:
    """Chưa xác nhận consent_confirmed phải trả về 422 CONSENT_REQUIRED."""
    fake_audio = io.BytesIO(b"RIFF" + b"\x00" * 100)
    files = {"file": ("test.wav", fake_audio, "audio/wav")}
    data = {"consent_confirmed": "false"}
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONSENT_REQUIRED"


def test_upload_meeting_unsupported_media_type_415(client: TestClient) -> None:
    """Tải lên đuôi file không hợp lệ phải trả về 415 UNSUPPORTED_MEDIA_TYPE."""
    fake_doc = io.BytesIO(b"%PDF-1.4...")
    files = {"file": ("notes.pdf", fake_doc, "application/pdf")}
    data = {"consent_confirmed": "true"}
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_upload_meeting_file_too_large_413(
    client: TestClient,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vượt quá dung lượng cho phép phải trả về 413 FILE_TOO_LARGE."""

    def mock_save_upload(*args, **kwargs):
        raise FileTooLargeError("File vượt quá giới hạn")

    monkeypatch.setattr(test_storage, "save_upload", mock_save_upload)

    fake_audio = io.BytesIO(b"RIFF" + b"\x00" * 100)
    files = {"file": ("large.wav", fake_audio, "audio/wav")}
    data = {"consent_confirmed": "true"}
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_upload_meeting_audio_invalid_cleans_file(
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tệp audio hỏng qua ffprobe phải trả về 422 AUDIO_INVALID và dọn dẹp file rác."""

    def mock_probe_error(*args, **kwargs):
        raise APIError(
            code="AUDIO_INVALID",
            message="Tệp không chứa luồng audio",
            status_code=422,
        )

    monkeypatch.setattr("app.api.v1.meetings.probe_audio", mock_probe_error)

    fake_audio = io.BytesIO(b"CORRUPTED_DATA")
    files = {"file": ("corrupted.wav", fake_audio, "audio/wav")}
    data = {"consent_confirmed": "true"}
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "AUDIO_INVALID"

    # Kiểm tra không có meeting nào trong DB
    meetings = test_db.execute(select(Meeting)).scalars().all()
    assert len(meetings) == 0

    # Kiểm tra thư mục audio không còn file rác nào
    audio_dir = test_storage.base_dir / "audio"
    if audio_dir.exists():
        assert len(list(audio_dir.iterdir())) == 0


def test_upload_meeting_db_error_rolls_back_and_cleans_file(
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lỗi DB khi insert Meeting/Job phải rollback và xóa file âm thanh trên đĩa."""
    # Mock db.flush để ném Exception
    orig_flush = test_db.flush

    def broken_flush(*args, **kwargs):
        raise RuntimeError("Database connection lost during insert")

    monkeypatch.setattr(test_db, "flush", broken_flush)

    fake_audio = io.BytesIO(b"RIFF" + b"\x00" * 100)
    files = {"file": ("rollback.wav", fake_audio, "audio/wav")}
    data = {"consent_confirmed": "true"}
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    with pytest.raises(RuntimeError, match="Database connection lost"):
        client.post("/api/v1/meetings", data=data, files=files, headers=headers)

    # Khôi phục flush để query DB
    monkeypatch.setattr(test_db, "flush", orig_flush)

    # Đảm bảo không có meeting nào lưu lại
    meetings = test_db.execute(select(Meeting)).scalars().all()
    assert len(meetings) == 0

    # Đảm bảo không còn file rác trên storage
    audio_dir = test_storage.base_dir / "audio"
    if audio_dir.exists():
        assert len(list(audio_dir.iterdir())) == 0


def test_upload_preserves_rejection_and_releases_key_when_file_cleanup_fails(
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_cleanup(_meeting_id: str) -> None:
        raise StorageError("CANARY_CLEANUP_ERROR")

    original_unlink = Path.unlink

    def fail_temp_unlink(path: Path, *args, **kwargs) -> None:
        if path.suffix == ".tmp" and path.is_relative_to(test_storage.base_dir / "audio"):
            raise PermissionError("CANARY_CLEANUP_ERROR")
        original_unlink(path, *args, **kwargs)

    data = {"consent_confirmed": "true"}
    files = {"file": ("sample.wav", b"sample", "audio/wav")}
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    with monkeypatch.context() as failed_storage:
        failed_storage.setattr(test_storage, "delete_meeting_files", fail_cleanup)
        failed_storage.setattr(test_storage, "chunk_size", 2)
        failed_storage.setattr(test_storage, "max_upload_bytes", 2)
        failed_storage.setattr(Path, "unlink", fail_temp_unlink)
        response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)

    assert response.status_code == 413
    assert "CANARY_CLEANUP_ERROR" not in response.text
    assert test_db.scalar(select(IdempotencyKey)) is None
    assert test_db.scalar(select(Meeting)) is None
    [leftover] = list((test_storage.base_dir / "audio").glob("*/upload_*.tmp"))
    assert leftover.read_bytes() == b"sa"

    retry = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert retry.status_code == 201
    retry_id = retry.json()["meeting"]["id"]

    # Phiên và storage khác mô phỏng worker tiếp nhận sau khi API đã kết thúc.
    worker_storage = LocalStorage(base_dir=test_storage.base_dir)
    with Session(test_db.get_bind()) as worker_db:
        preview = run_retention_cleanup(worker_db, worker_storage, dry_run=True)
        assert preview.failed_uploads_cleaned == 1
        assert leftover.is_file()
        with monkeypatch.context() as failed_storage:
            failed_storage.setattr(worker_storage, "delete_meeting_files", fail_cleanup)
            result = run_retention_cleanup(worker_db, worker_storage)
            assert result.file_cleanup_failures == 1
        assert leftover.is_file()
        result = run_retention_cleanup(worker_db, worker_storage)
        assert (result.failed_uploads_cleaned, result.file_cleanup_failures) == (1, 0)
        assert worker_db.get(FailedUploadCleanup, leftover.parent.name) is None

    assert not leftover.exists()
    assert worker_storage.get_audio_path(retry_id, "wav").read_bytes() == b"sample"


def test_upload_rejects_overlong_audio_before_enqueue(
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "MAX_DURATION_SEC", 90)
    duration = 90.001
    monkeypatch.setattr(
        "app.api.v1.meetings.probe_audio",
        lambda **_: AudioProbeResult(duration_sec=duration, format_name="wav"),
    )
    payload = {
        "data": {"consent_confirmed": "true"},
        "files": {"file": ("sample.wav", b"sample", "audio/wav")},
        "headers": {"Idempotency-Key": str(uuid.uuid4())},
    }
    rejected = client.post("/api/v1/meetings", **payload)
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "AUDIO_TOO_LONG"
    for model in (Meeting, Job, IdempotencyKey):
        assert test_db.scalar(select(model)) is None
    assert not list((test_storage.base_dir / "audio").iterdir())

    duration = 90.0
    accepted = client.post("/api/v1/meetings", **payload)
    assert accepted.status_code == 201
    assert accepted.json()["meeting"]["duration_sec"] == 90.0


def test_upload_enqueues_audio_with_unknown_duration(
    client: TestClient, test_db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.api.v1.meetings.probe_audio",
        lambda **_: AudioProbeResult(duration_sec=None, format_name="webm"),
    )
    response = client.post(
        "/api/v1/meetings",
        data={"consent_confirmed": "true"},
        files={"file": ("sample.webm", b"sample", "audio/webm")},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 201
    assert response.json()["meeting"]["duration_sec"] is None
    assert test_db.scalar(select(Meeting)).duration_sec is None
    assert test_db.scalar(select(Job)).status == "queued"


@pytest.mark.parametrize("invalid_duration", [float("nan"), float("inf"), -1.0])
def test_upload_rejects_invalid_duration_and_releases_key(
    invalid_duration: float,
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    duration = invalid_duration
    monkeypatch.setattr(
        "app.api.v1.meetings.probe_audio",
        lambda **_: AudioProbeResult(duration_sec=duration, format_name="wav"),
    )
    payload = {
        "data": {"consent_confirmed": "true"},
        "files": {"file": ("sample.wav", b"sample", "audio/wav")},
        "headers": {"Idempotency-Key": str(uuid.uuid4())},
    }
    rejected = client.post("/api/v1/meetings", **payload)
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "AUDIO_INVALID"
    for model in (Meeting, Job, IdempotencyKey):
        assert test_db.scalar(select(model)) is None
    assert not list((test_storage.base_dir / "audio").iterdir())

    duration = 10.0
    accepted = client.post("/api/v1/meetings", **payload)
    assert accepted.status_code == 201
    assert accepted.json()["meeting"]["duration_sec"] == 10.0


def test_upload_stops_hashing_oversized_stream(
    test_db: Session,
    test_storage: LocalStorage,
    auth_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MeteredFile(io.BytesIO):
        bytes_read = 0

        def read(self, size: int = -1) -> bytes:
            chunk = super().read(size)
            self.bytes_read += len(chunk)
            return chunk

    mib = 1024 * 1024
    monkeypatch.setattr(get_settings(), "MAX_UPLOAD_MB", 1)
    monkeypatch.setattr(test_storage, "max_upload_bytes", mib)
    with MeteredFile(b"a" * (4 * mib)) as stream:
        upload = UploadFile(
            stream, filename="large.wav", headers=Headers({"content-type": "audio/wav"})
        )
        with pytest.raises(APIError) as rejected:
            handle_meeting_upload(
                test_db, test_storage, upload, auth_user.id, str(uuid.uuid4()), probe=probe_audio
            )
        assert rejected.value.status_code == 413
        assert stream.bytes_read <= 2 * mib
    assert test_db.scalar(select(IdempotencyKey)) is None
    assert not (test_storage.base_dir / "audio").exists()


def test_upload_rejected_by_admission_leaves_no_partial_resources(
    client: TestClient, test_db: Session, test_storage: LocalStorage
) -> None:
    entered = Event()
    release = Event()

    async def hold_one_slot(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/hold":
            entered.set()
            assert await asyncio.to_thread(release.wait, 5)
            await Response(status_code=204)(scope, receive, send)
            return
        await client.app(scope, receive, send)

    gateway = AdmissionControlMiddleware(hold_one_slot, max_inflight=1, queue_timeout_sec=0.1)
    route = "/api/v1/meetings"
    data = {"consent_confirmed": "true"}
    files = {"file": ("sample.wav", b"sample", "audio/wav")}
    key = str(uuid.uuid4())
    headers = {"Idempotency-Key": key}
    with TestClient(gateway) as gateway_client, ThreadPoolExecutor(max_workers=1) as executor:
        busy = executor.submit(gateway_client.get, "/hold")
        try:
            assert entered.wait(3)
            rejected = gateway_client.post(route, data=data, files=files, headers=headers)
            assert rejected.status_code == 503
            assert rejected.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
            assert int(rejected.headers["Retry-After"]) > 0
            for model in (Meeting, Job, IdempotencyKey):
                assert test_db.scalar(select(model)) is None
            assert not (test_storage.base_dir / "audio").exists()
        finally:
            release.set()
        assert busy.result(timeout=3).status_code == 204
        retry = gateway_client.post(route, data=data, files=files, headers=headers)

    assert retry.status_code == 201
    meeting_id = retry.json()["meeting"]["id"]
    assert test_db.scalar(select(Meeting)).id == meeting_id
    assert test_db.scalar(select(Job)).meeting_id == meeting_id
    record = test_db.scalars(select(IdempotencyKey)).one()
    assert (record.key, record.status) == (key, "completed")
    assert list((test_storage.base_dir / "audio").glob("*/*")) == [
        test_storage.get_audio_path(meeting_id, "wav")
    ]


def test_upload_meeting_query_count_budget(
    client: TestClient,
    test_db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /meetings không được vượt quá 6 truy vấn SQL (loại bỏ query thừa và lazy load)."""
    from sqlalchemy import event

    mock_probe = AudioProbeResult(
        duration_sec=10.0,
        sample_rate=16000,
        channels=1,
        format_name="wav",
    )
    monkeypatch.setattr("app.api.v1.meetings.probe_audio", lambda **_: mock_probe)

    query_count = 0
    engine = test_db.bind

    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        nonlocal query_count
        query_count += 1

    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    try:
        fake_audio = io.BytesIO(b"RIFF" + b"\x00" * 100)
        files = {"file": ("budget.wav", fake_audio, "audio/wav")}
        data = {"consent_confirmed": "true", "title": "Budget Meeting"}
        headers = {"Idempotency-Key": str(uuid.uuid4())}

        response = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
        assert response.status_code == 201

        # Ngân sách: tối đa 6 câu lệnh SQL (1 auth, 1 idempotency select, 1 idempotency insert,
        # 1 insert meeting, 1 insert job, 1 update idempotency). Không được có lazy load sau commit.
        assert query_count <= 6, f"Số lượng truy vấn thực tế là {query_count}, vượt ngưỡng 6"
    finally:
        event.remove(engine, "before_cursor_execute", before_cursor_execute)


def test_meeting_audio_reports_real_size_and_null_when_removed(
    client: TestClient,
    test_db: Session,
    test_storage: LocalStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /meetings/{id} và /meetings trả size_bytes thật, hoặc null + available=False khi mất."""
    from datetime import UTC, datetime, timedelta

    payload_bytes = b"RIFF" + b"\x01" * 1230
    expected_size = len(payload_bytes)
    files = {"file": ("size_check.wav", io.BytesIO(payload_bytes), "audio/wav")}
    data = {"consent_confirmed": "true", "title": "Kiểm tra size_bytes"}
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    create_res = client.post("/api/v1/meetings", data=data, files=files, headers=headers)
    assert create_res.status_code == 201
    meeting_id = create_res.json()["meeting"]["id"]
    assert create_res.json()["meeting"]["audio"]["size_bytes"] == expected_size

    # Kiểm tra lấy kích thước qua storage mà không mở file
    def _fail_open(*_args, **_kwargs):
        raise AssertionError("Không được mở tệp audio để tính size_bytes")

    with monkeypatch.context() as mp:
        mp.setattr("builtins.open", _fail_open)

        detail_res = client.get(f"/api/v1/meetings/{meeting_id}")
        assert detail_res.status_code == 200
        assert detail_res.json()["audio"]["available"] is True
        assert detail_res.json()["audio"]["size_bytes"] == expected_size

        list_res = client.get("/api/v1/meetings?page=1&page_size=10")
        assert list_res.status_code == 200
        assert list_res.json()["items"][0]["audio"]["available"] is True
        assert list_res.json()["items"][0]["audio"]["size_bytes"] == expected_size

    # Sau khi hết hạn lưu và dọn dẹp: audio.available=False và audio.size_bytes=None
    meeting_row = test_db.get(Meeting, meeting_id)
    assert meeting_row is not None
    job_row = test_db.execute(select(Job).where(Job.meeting_id == meeting_id)).scalar_one()
    job_row.status = "succeeded"
    meeting_row.retention_until = datetime.now(UTC) - timedelta(days=1)
    test_db.commit()

    run_retention_cleanup(test_db, storage=test_storage, now=datetime.now(UTC))

    after_res = client.get(f"/api/v1/meetings/{meeting_id}")
    assert after_res.status_code == 200
    assert after_res.json()["audio"]["available"] is False
    assert after_res.json()["audio"]["size_bytes"] is None


def test_audio_missing_without_retention_is_unavailable(
    client: TestClient, test_db: Session, test_storage: LocalStorage
) -> None:
    """File bị mất ngoài retention phải được báo giống nhau trên detail, list và player."""
    response = client.post(
        "/api/v1/meetings",
        data={"consent_confirmed": "true"},
        files={"file": ("missing.wav", b"RIFF" + b"\x01" * 1230, "audio/wav")},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 201
    meeting_id = response.json()["meeting"]["id"]
    test_storage.get_audio_path(meeting_id, "wav").unlink()
    assert test_db.get(Meeting, meeting_id).audio_path is not None

    detail = client.get(f"/api/v1/meetings/{meeting_id}")
    listing = client.get("/api/v1/meetings")
    assert detail.status_code == listing.status_code == 200
    for audio in (detail.json()["audio"], listing.json()["items"][0]["audio"]):
        assert audio["available"] is False
        assert audio["size_bytes"] is None
    assert client.get(f"/api/v1/meetings/{meeting_id}/audio").status_code == 404


def test_audio_outside_storage_is_unavailable(
    client: TestClient, test_db: Session, test_storage: LocalStorage, tmp_path: Path
) -> None:
    """List/detail không được báo dung lượng hoặc có audio ở ngoài storage."""
    response = client.post(
        "/api/v1/meetings",
        data={"consent_confirmed": "true"},
        files={"file": ("outside.wav", b"RIFF" + b"\x01" * 1230, "audio/wav")},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 201
    meeting_id = response.json()["meeting"]["id"]
    outside = tmp_path / "outside.wav"
    outside.write_bytes(b"outside")
    storage = LocalStorage(base_dir=tmp_path / "isolated")
    client.app.dependency_overrides[get_storage] = lambda: storage
    meeting = test_db.get(Meeting, meeting_id)
    meeting.audio_path = "../outside.wav"
    test_db.commit()
    detail = client.get(f"/api/v1/meetings/{meeting_id}")
    listing = client.get("/api/v1/meetings")
    assert detail.status_code == listing.status_code == 200
    for audio in (detail.json()["audio"], listing.json()["items"][0]["audio"]):
        assert audio["available"] is False
        assert audio["size_bytes"] is None
    assert client.get(f"/api/v1/meetings/{meeting_id}/audio").status_code == 404


@pytest.mark.parametrize(
    ("filename", "client_mime", "expected_mime"),
    [
        ("hop.wav", "application/octet-stream", "audio/wav"),
        ("hop.m4a", "audio/x-m4a", "audio/mp4"),
        ("hop.mp3", "audio/mp3", "audio/mpeg"),
    ],
)
def test_upload_response_reports_the_same_audio_mime_as_reads(
    client: TestClient, filename: str, client_mime: str, expected_mime: str
) -> None:
    """Upload, chi tiết và phát audio dùng cùng MIME theo đuôi file, không lặp MIME client gửi."""
    uploaded = client.post(
        "/api/v1/meetings",
        data={"title": "MIME", "consent_confirmed": "true"},
        files={"file": (filename, io.BytesIO(b"\x00" * 100), client_mime)},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert uploaded.status_code == 201, uploaded.text
    meeting = uploaded.json()["meeting"]

    detail = client.get(f"/api/v1/meetings/{meeting['id']}").json()
    assert meeting["audio"]["mime_type"] == expected_mime
    assert detail["audio"]["mime_type"] == expected_mime
