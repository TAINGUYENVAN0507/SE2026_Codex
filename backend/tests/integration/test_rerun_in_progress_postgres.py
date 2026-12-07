"""Job chạy lại đang chờ: tóm tắt báo `pending`, bản sửa không bị ghi đè (BE-10, BE-16).

C review #90 ngày 2026-12-01 trên PostgreSQL 16:
- `main` `176d1c0`: cuộc họp `partial` nhận job tóm tắt mới thì `GET /summary` trả `pending`,
  giao diện poll đến khi có tóm tắt. Với #90 (giữ `partial` khi nhận job) API trả `failed`,
  nút "Tạo lại tóm tắt" hiện lại và tóm tắt mới không tự hiện. Ca bảo vệ dưới đây xanh trên
  `main` và phải còn xanh sau khi B sửa #90.
- Có từ trước trên `main`: job chạy lại từ `asr` đang chờ mà `PATCH` đoạn thoại hoặc tên người nói
  vẫn trả 200, rồi worker ghi transcript mới và bản sửa mất. Đánh `xfail` strict, giao B.
"""

import json
import logging
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from time import perf_counter, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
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

pytestmark = pytest.mark.pg_concurrent


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(base_dir=tmp_path)


def _wait_for_meeting_lock(db: Session, future) -> None:
    """Chờ PostgreSQL xác nhận request bị chặn, tránh đoán thứ tự bằng sleep cố định."""
    deadline = perf_counter() + 3
    with db.get_bind().connect().execution_options(isolation_level="AUTOCOMMIT") as monitor:
        while perf_counter() < deadline:
            if future.done():
                raise AssertionError("Request kết thúc trước khi đợi khóa hàng cuộc họp.")
            waiting = monitor.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND wait_event_type = 'Lock' "
                    "AND cardinality(pg_blocking_pids(pid)) > 0 AND query ILIKE '%meetings%'"
                )
            )
            if waiting:
                return
            sleep(0.01)
    raise AssertionError("Không quan sát được request đợi khóa hàng cuộc họp.")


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


@pytest.mark.parametrize("scenario", ["summary_pending", "transcript_edit"])
def test_runbook_rerun_steps_on_postgres(
    db_session: Session, storage: LocalStorage, make_client, caplog, scenario: str
) -> None:
    """Đo từng bước API, SQL, log và metric của runbook với dữ liệu tổng hợp."""
    caplog.set_level(logging.INFO)
    timings = {}
    observations = {}
    started = perf_counter()

    def measure(name, operation):
        before = perf_counter()
        result = operation()
        timings[name] = round((perf_counter() - before) * 1000, 3)
        return result

    user, meeting, speaker, segment = _meeting_with_transcript(
        db_session, storage, "partial" if scenario == "summary_pending" else "ready", "failed"
    )
    with make_client(user) as client:
        base = f"/api/v1/meetings/{meeting.id}"
        accepted = measure(
            "create_job_ms", lambda: client.post(f"{base}/jobs", json={"from_stage": "asr"})
        )
        assert accepted.status_code == 202
        job_id = accepted.json()["id"]
        detail = measure("get_meeting_ms", lambda: client.get(base))
        assert detail.status_code == 200
        assert detail.json()["latest_job_id"] == job_id

        def query_database():
            params = {"meeting_id": meeting.id}
            meeting_row = db_session.execute(
                text("SELECT id, status, updated_at FROM meetings WHERE id = :meeting_id"), params
            ).one()
            jobs = db_session.execute(
                text(
                    "SELECT id, status, stage, from_stage, error_code, created_at, finished_at "
                    "FROM jobs WHERE meeting_id = :meeting_id "
                    "ORDER BY created_at DESC, id DESC LIMIT 5"
                ),
                params,
            ).all()
            edits = db_session.execute(
                text(
                    "SELECT entity_type, entity_id, action, field, created_at FROM edit_events "
                    "WHERE meeting_id = :meeting_id AND entity_type IN ('segment', 'speaker') "
                    "ORDER BY created_at DESC"
                ),
                params,
            ).all()
            return meeting_row.status, jobs[0].status, len(edits)

        observations["database_before_worker"] = measure("sql_before_ms", query_database)
        assert observations["database_before_worker"][1:] == ("queued", 0)
        summary = measure("summary_before_ms", lambda: client.get(f"{base}/summary"))
        assert summary.status_code == 200 and summary.json()["status"] == "pending"
        observations["summary_before"] = summary.json()["status"]

        if scenario == "transcript_edit":
            edited = measure(
                "segment_edit_ms",
                lambda: client.patch(
                    f"{base}/segments/{segment.id}", json={"text": "bản sửa tổng hợp", "version": 1}
                ),
            )
            renamed = measure(
                "speaker_edit_ms",
                lambda: client.patch(
                    f"{base}/speakers/{speaker.id}",
                    json={"display_name": "Người nói thử", "version": 1},
                ),
            )
            for response in (edited, renamed):
                assert response.status_code == 409
                assert response.json()["error"]["code"] == "JOB_ALREADY_ACTIVE"
            db_session.expire_all()
            observations["segment_matches_ai"] = segment.text == segment.ai_text
            observations["speaker_matches_default"] = speaker.display_name == speaker.default_name
            assert observations["segment_matches_ai"] and observations["speaker_matches_default"]

        metrics_before = measure("metrics_before_ms", lambda: client.get("/metrics"))
        assert metrics_before.status_code == 200
        assert (
            'jobs_failed_total{error_code="LLM_REQUEST_INVALID",stage="summarize"} 1.0'
            in metrics_before.text
        )
        assert measure(
            "worker_ms",
            lambda: run_worker_once(
                db_session, storage=storage, worker_id="runbook-measure", backend="fake"
            ),
        )
        observations["database_after_worker"] = measure("sql_after_ms", query_database)
        assert observations["database_after_worker"][1:] == ("succeeded", 0)
        finished = measure("summary_after_ms", lambda: client.get(f"{base}/summary"))
        assert finished.status_code == 200 and finished.json()["status"] == "ready"
        observations["summary_after"] = finished.json()["status"]
        metrics_after = measure("metrics_after_ms", lambda: client.get("/metrics"))
        assert metrics_after.status_code == 200
        observations["stage_count_metric"] = next(
            line
            for line in metrics_after.text.splitlines()
            if line.startswith('pipeline_stage_duration_seconds_count{stage="summarize"}')
        )
        assert float(observations["stage_count_metric"].rsplit(" ", 1)[1]) > 0

        def filter_events():
            return [
                record.event
                for record in caplog.records
                if getattr(record, "job_id", None) == job_id
                and getattr(record, "event", None)
                in {
                    "job_created",
                    "job_claimed",
                    "job_retry_scheduled",
                    "job_failed",
                    "job_succeeded",
                }
            ]

        observations["events"] = measure("filter_logs_ms", filter_events)
        assert observations["events"] == ["job_created", "job_claimed", "job_succeeded"]
    timings["total_ms"] = round((perf_counter() - started) * 1000, 3)
    print(
        "RUNBOOK_MEASUREMENT="
        + json.dumps(
            {
                "scenario": scenario,
                "timings": timings,
                "observations": observations,
            },
            ensure_ascii=False,
        )
    )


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


@pytest.mark.parametrize("edit", ["segment", "speaker"])
def test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock(
    db_session: Session, storage: LocalStorage, monkeypatch, edit: str
) -> None:
    """Kết nối riêng buộc job đợi transaction sửa rồi phải thấy bản sửa đã commit."""
    user, meeting, speaker, segment = _meeting_with_transcript(
        db_session, storage, "ready", "succeeded"
    )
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
    from app.api.v1 import speakers as speaker_routes

    edit_routes = segment_routes if edit == "segment" else speaker_routes
    record_edit = edit_routes.record_edit

    def pause_after_edit(*args, **kwargs):
        result = record_edit(*args, **kwargs)
        edit_checked.set()
        if not allow_edit_commit.wait(timeout=10):
            raise TimeoutError("Không nhận được tín hiệu cho phép commit bản sửa.")
        return result

    monkeypatch.setattr(edit_routes, "record_edit", pause_after_edit)
    edit_client = make_isolated_client()
    rerun_client = make_isolated_client()
    base = f"/api/v1/meetings/{meeting.id}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            edit_future = pool.submit(
                edit_client.patch,
                f"{base}/segments/{segment.id}"
                if edit == "segment"
                else f"{base}/speakers/{speaker.id}",
                json={"text": "bản sửa đã được khóa", "version": 1}
                if edit == "segment"
                else {"display_name": "Người nói đã sửa", "version": 1},
            )
            assert edit_checked.wait(timeout=5), "Request sửa không tới bước ghi audit."
            rerun_future = pool.submit(
                rerun_client.post, f"{base}/jobs", json={"from_stage": "asr"}
            )
            _wait_for_meeting_lock(db_session, rerun_future)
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


def test_a_keyed_rerun_keeps_the_meeting_lock_until_its_job_is_committed(
    db_session: Session, storage: LocalStorage, monkeypatch
) -> None:
    """Chạy lại có Idempotency-Key đi trước: bản sửa phải đợi khóa rồi nhận 409.

    Chiều ngược với `test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock`:
    request chạy lại đã qua bước kiểm `HAS_USER_EDITS` nhưng chưa commit job thì dừng lại.
    Nếu khóa hàng cuộc họp còn giữ, request sửa phải đợi; khi job đã commit, bước kiểm job
    đang hoạt động của request sửa trả 409 `JOB_ALREADY_ACTIVE`.
    """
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

    rerun_checked = Event()
    allow_rerun_commit = Event()
    from app.api.v1 import jobs as job_routes

    retention_check = job_routes.is_audio_retention_expired

    def pause_after_edit_check(*args, **kwargs):
        # Được gọi sau bước kiểm HAS_USER_EDITS và trước khi tạo job.
        result = retention_check(*args, **kwargs)
        rerun_checked.set()
        if not allow_rerun_commit.wait(timeout=10):
            raise TimeoutError("Không nhận được tín hiệu cho phép tạo job.")
        return result

    monkeypatch.setattr(job_routes, "is_audio_retention_expired", pause_after_edit_check)
    rerun_client = make_isolated_client()
    edit_client = make_isolated_client()
    base = f"/api/v1/meetings/{meeting.id}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            rerun_future = pool.submit(
                rerun_client.post,
                f"{base}/jobs",
                json={"from_stage": "asr"},
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert rerun_checked.wait(timeout=5), "Request chạy lại không tới bước tạo job."
            edit_future = pool.submit(
                edit_client.patch,
                f"{base}/segments/{segment.id}",
                json={"text": "bản sửa chen vào lúc job sắp tạo", "version": 1},
            )
            _wait_for_meeting_lock(db_session, edit_future)
            allow_rerun_commit.set()
            rerun = rerun_future.result(timeout=5)
            edited = edit_future.result(timeout=5)
        finally:
            allow_rerun_commit.set()
            rerun_client.close()
            edit_client.close()

    assert rerun.status_code == 202, rerun.text[:300]
    assert edited.status_code == 409, edited.text[:300]
    assert edited.json()["error"]["code"] == "JOB_ALREADY_ACTIVE"


@pytest.mark.parametrize("route", ["segment", "speaker", "rerun", "keyed-rerun"])
def test_busy_meeting_lock_returns_503_with_a_bounded_wait(
    db_session: Session, storage: LocalStorage, monkeypatch, route: str, caplog
) -> None:
    """Khóa do kết nối riêng giữ phải cắt request, không đổi dữ liệu hay giữ key đang xử lý."""
    from app.core.config import get_settings
    from app.db.models.idempotency import IdempotencyKey

    monkeypatch.setenv("DB_LOCK_TIMEOUT_MS", "150")
    get_settings.cache_clear()
    user, meeting, speaker, segment = _meeting_with_transcript(
        db_session, storage, "ready", "succeeded"
    )
    engine = db_session.get_bind()
    meeting_id, speaker_id, segment_id = meeting.id, speaker.id, segment.id
    db_session.rollback()
    app = create_app()

    def independent_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = independent_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_storage] = lambda: storage
    base = f"/api/v1/meetings/{meeting_id}"
    key = str(uuid.uuid4())
    caplog.set_level(logging.WARNING)
    try:
        with Session(engine) as blocker, TestClient(app, raise_server_exceptions=False) as client:
            blocker.execute(select(Meeting).where(Meeting.id == meeting_id).with_for_update())
            # Bản cũ không có lock_timeout; statement_timeout chỉ giúp test đỏ kết thúc hữu hạn.
            from sqlalchemy import event

            def bound_old_code(connection, cursor, statement, parameters, context, executemany):
                if "FOR UPDATE" in statement:
                    cursor.execute("SET LOCAL statement_timeout = '900ms'")

            event.listen(engine, "before_cursor_execute", bound_old_code)
            try:
                started = perf_counter()
                if route == "segment":
                    response = client.patch(
                        f"{base}/segments/{segment_id}", json={"text": "bản sửa", "version": 1}
                    )
                elif route == "speaker":
                    response = client.patch(
                        f"{base}/speakers/{speaker_id}",
                        json={"display_name": "Người nói mới", "version": 1},
                    )
                else:
                    response = client.post(
                        f"{base}/jobs",
                        json={"from_stage": "asr"},
                        headers={"Idempotency-Key": key} if route == "keyed-rerun" else {},
                    )
                elapsed = perf_counter() - started
            finally:
                event.remove(engine, "before_cursor_execute", bound_old_code)
            assert response.status_code == 503, response.text
            assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
            assert response.headers["Retry-After"] == "2"
            assert elapsed < 1.15
            assert any(
                getattr(record, "event", None) == "meeting_lock_timeout"
                for record in caplog.records
            )
            blocker.rollback()
            retried = client.patch(
                f"{base}/segments/{segment_id}", json={"text": "bản sửa sau khóa", "version": 1}
            )
            assert retried.status_code == 200
        assert (
            db_session.scalar(
                select(IdempotencyKey).where(
                    IdempotencyKey.key == key, IdempotencyKey.status == "processing"
                )
            )
            is None
        )
        assert db_session.get(Speaker, speaker_id).version == 1
        print(
            "LOCK_TIMEOUT_MEASUREMENT=" + json.dumps({"route": route, "elapsed_ms": elapsed * 1000})
        )
    finally:
        get_settings.cache_clear()


def test_key_is_released_if_relocking_after_idempotency_commit_times_out(
    db_session: Session, storage: LocalStorage, make_client, monkeypatch
) -> None:
    """Transaction chen giữa hai lần khóa không được để key vĩnh viễn ở processing."""
    from app.api.v1 import jobs as job_routes
    from app.core.config import get_settings
    from app.db.models.idempotency import IdempotencyKey

    monkeypatch.setenv("DB_LOCK_TIMEOUT_MS", "100")
    get_settings.cache_clear()
    user, meeting, _, _ = _meeting_with_transcript(db_session, storage, "ready", "succeeded")
    meeting_id = meeting.id
    acquire = job_routes.acquire_meeting_lock
    calls = 0
    key = str(uuid.uuid4())
    try:
        with Session(db_session.get_bind()) as blocker, make_client(user) as client:

            def lock_between_transactions(db, statement):
                nonlocal calls
                calls += 1
                if calls == 2:
                    blocker.execute(
                        select(Meeting).where(Meeting.id == meeting_id).with_for_update()
                    )
                return acquire(db, statement)

            monkeypatch.setattr(job_routes, "acquire_meeting_lock", lock_between_transactions)
            base = f"/api/v1/meetings/{meeting_id}/jobs"
            response = client.post(
                base, json={"from_stage": "asr"}, headers={"Idempotency-Key": key}
            )
            assert response.status_code == 503, response.text
            assert response.headers["Retry-After"] == "2"
            assert (
                db_session.scalar(select(IdempotencyKey).where(IdempotencyKey.key == key)) is None
            )
            blocker.rollback()
            retried = client.post(
                base, json={"from_stage": "asr"}, headers={"Idempotency-Key": key}
            )
            assert retried.status_code == 202, retried.text
    finally:
        get_settings.cache_clear()


def test_relocking_refreshes_a_meeting_loaded_after_the_idempotency_commit(
    db_session: Session, storage: LocalStorage
) -> None:
    """Dù expire_on_commit mặc định bật, object có thể đã được đọc lại trước khi khóa."""
    from app.services.meetings.locking import acquire_meeting_lock

    _, meeting, _, _ = _meeting_with_transcript(db_session, storage, "ready", "succeeded")
    meeting_id = meeting.id
    db_session.commit()
    assert meeting.status == "ready"
    with Session(db_session.get_bind()) as other:
        changed = other.get(Meeting, meeting_id)
        changed.status = "partial"
        other.commit()
    locked = acquire_meeting_lock(
        db_session, select(Meeting).where(Meeting.id == meeting_id).with_for_update()
    )
    assert locked is meeting
    assert locked.status == "partial", "Khóa lại phải làm mới object đã có trong identity map."
