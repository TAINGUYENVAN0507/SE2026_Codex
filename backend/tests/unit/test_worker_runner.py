"""Kiểm thử worker chạy pipeline qua run_job với backend fake (BE-06).

Bao gồm:
- Job ở trạng thái queued được claim và xử lý hoàn tất qua fake pipeline.
- File job.json và các artifact được sinh trong artifacts/{meeting_id}/{job_id}/.
- Trạng thái job chuyển thành succeeded và meeting chuyển thành ready.
- Cập nhật tiến độ progress và stage_status.
"""

import json
import os
import threading
import uuid
from collections.abc import Generator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from meeting_pipeline.errors import ErrorCode, PermanentPipelineError
from meeting_pipeline.runner import Stage, overall_progress
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.metrics import PIPELINE_STAGE_DURATION_SECONDS
from app.db.base import Base
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.services.retention import CleanupResult
from app.services.storage import Storage
from app.services.storage.local import LocalStorage
from app.worker.queue import claim_job, enqueue_job
from app.worker.reaper import reap_expired_jobs
from app.worker.runner import process_job, run_job, run_worker_loop, run_worker_once


@pytest.fixture
def test_db() -> Generator[Session, None, None]:
    """Tạo database SQLite in-memory dùng cho test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [
        User.__table__,
        Meeting.__table__,
        Job.__table__,
        AIOutput.__table__,
        Speaker.__table__,
        Segment.__table__,
        Summary.__table__,
        ActionItem.__table__,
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
def test_storage(tmp_path: Path) -> Storage:
    """Tạo LocalStorage với thư mục tạm tmp_path."""
    return LocalStorage(base_dir=tmp_path)


@pytest.fixture
def sample_user(test_db: Session) -> User:
    """Tạo user mẫu."""
    user = User(
        id=str(uuid.uuid4()),
        email="worker_runner@example.com",
        display_name="Worker Runner",
        password_hash="hash",
    )
    test_db.add(user)
    test_db.commit()
    return user


@pytest.fixture
def sample_meeting_with_audio(
    test_db: Session, sample_user: User, test_storage: Storage
) -> Meeting:
    """Tạo meeting mẫu có tệp âm thanh hợp lệ trong storage."""
    meeting_id = str(uuid.uuid4())
    audio_data = b"RIFF....WAVEfmt ...."  # Dữ liệu giả lập

    res = test_storage.save_upload(meeting_id=meeting_id, extension="wav", stream=audio_data)

    meeting = Meeting(
        id=meeting_id,
        owner_id=sample_user.id,
        title="Cuộc họp kiểm thử fake pipeline",
        source="upload",
        status="queued",
        duration_sec=60.0,
        audio_path=res.path,
        audio_sha256=res.sha256,
        version=1,
    )
    test_db.add(meeting)
    test_db.commit()
    return meeting


def test_worker_rejects_audio_outside_storage(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker phải từ chối file ngoài storage trước khi gọi pipeline."""
    meeting = sample_meeting_with_audio
    outside = tmp_path / "outside.wav"
    outside.write_bytes(b"outside-storage")
    meeting.audio_path = "../outside.wav"
    enqueue_job(test_db, meeting_id=meeting.id)
    test_db.commit()
    storage = LocalStorage(base_dir=tmp_path / "storage")
    pipeline = MagicMock()
    monkeypatch.setattr("app.worker.runner.run_job", pipeline)
    assert run_worker_once(test_db, storage=storage, worker_id="safe-worker", backend="fake")
    pipeline.assert_not_called()
    job = test_db.execute(select(Job).where(Job.meeting_id == meeting.id)).scalar_one()
    assert job.status == "failed"
    assert job.error_code == "AUDIO_NOT_FOUND"
    assert job.error_message == "Không tìm thấy tệp âm thanh trên hệ thống lưu trữ."


def test_worker_reports_expired_audio_after_retention(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Audio đã hết hạn và bị xóa phải báo AUDIO_EXPIRED."""
    meeting = sample_meeting_with_audio
    meeting.retention_until = datetime(2026, 1, 1, tzinfo=UTC)
    enqueue_job(test_db, meeting_id=meeting.id)
    test_db.commit()
    pipeline = MagicMock()
    monkeypatch.setattr("app.worker.runner.run_job", pipeline)
    assert run_worker_once(
        test_db,
        storage=LocalStorage(base_dir=tmp_path / "empty"),
        worker_id="expired-worker",
        backend="fake",
        now=datetime(2026, 1, 2, tzinfo=UTC),
    )
    pipeline.assert_not_called()
    job = test_db.execute(select(Job).where(Job.meeting_id == meeting.id)).scalar_one()
    assert job.error_code == "AUDIO_EXPIRED"
    assert job.error_message == "Tệp âm thanh đã hết hạn lưu trữ và đã được dọn dẹp."


def test_worker_reports_missing_audio_before_retention_expiry(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """File audio bị mất khi chưa hết hạn phải báo AUDIO_NOT_FOUND kèm thông điệp khớp mã."""
    meeting = sample_meeting_with_audio
    meeting.retention_until = datetime(2026, 12, 31)  # naive datetime để kiểm tra chuẩn hóa UTC
    enqueue_job(test_db, meeting_id=meeting.id)
    test_db.commit()
    pipeline = MagicMock()
    monkeypatch.setattr("app.worker.runner.run_job", pipeline)
    assert run_worker_once(
        test_db,
        storage=LocalStorage(base_dir=tmp_path / "empty"),
        worker_id="missing-worker",
        backend="fake",
        now=datetime(2026, 1, 2, tzinfo=UTC),
    )
    pipeline.assert_not_called()
    job = test_db.execute(select(Job).where(Job.meeting_id == meeting.id)).scalar_one()
    assert job.error_code == "AUDIO_NOT_FOUND"
    assert job.error_message == "Không tìm thấy tệp âm thanh trên hệ thống lưu trữ."


def test_worker_run_queued_job_to_succeeded(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
) -> None:
    """Job queued được claim và chạy hết fake pipeline thành công."""
    meeting = sample_meeting_with_audio
    job = enqueue_job(test_db, meeting_id=meeting.id)
    test_db.commit()
    job_id = job.id

    stages_done: list[str] = []

    def on_stage_done(stage, artifact_path):
        stages_done.append(stage.value)
        assert artifact_path.is_file()

    # Worker chạy 1 vòng lặp claim và xử lý
    ran = run_worker_once(
        test_db,
        storage=test_storage,
        worker_id="test-worker-1",
        backend="fake",
        on_stage_done_callback=on_stage_done,
    )
    assert ran is True

    # Kiểm tra job trong database
    test_db.refresh(job)
    assert job.status == "succeeded"
    assert job.progress == 1.0
    assert job.locked_by is None
    assert job.locked_until is None

    # Kiểm tra meeting
    test_db.refresh(meeting)
    assert meeting.status == "ready"

    # Kiểm tra các stage đã hoàn thành
    expected_stages = ["preprocess", "vad", "asr", "diarize", "merge", "summarize"]
    assert stages_done == expected_stages

    # Kiểm tra thư mục workdir và file job.json
    workdir = test_storage.base_dir / "artifacts" / meeting.id / job_id
    assert workdir.is_dir()

    job_json_file = workdir / "job.json"
    assert job_json_file.is_file()

    with open(job_json_file, encoding="utf-8") as f:
        job_data = json.load(f)
    assert job_data["meeting_id"] == meeting.id
    assert job_data["job_id"] == job_id

    # Kiểm tra các artifact JSON của từng stage đã sinh ra
    assert (workdir / "preprocess.json").is_file()
    assert (workdir / "vad.json").is_file()
    assert (workdir / "asr.json").is_file()
    assert (workdir / "diarization.json").is_file()
    assert (workdir / "transcript.json").is_file()
    assert (workdir / "summary.json").is_file()

    # Kiểm tra summary và action items đã được persist vào cơ sở dữ liệu
    summary_record = test_db.execute(
        select(Summary).where(Summary.meeting_id == meeting.id)
    ).scalar_one_or_none()
    assert summary_record is not None
    assert summary_record.status == "ready"

    action_items = (
        test_db.execute(select(ActionItem).where(ActionItem.meeting_id == meeting.id))
        .scalars()
        .all()
    )
    assert len(action_items) > 0

    # Kiểm tra metric thời lượng stage được ghi nhận từ outcome.timings (BE-19)
    samples = PIPELINE_STAGE_DURATION_SECONDS.collect()[0].samples
    stage_counts = {
        s.labels.get("stage"): s.value
        for s in samples
        if s.name == "pipeline_stage_duration_seconds_count"
    }
    for stg in expected_stages:
        assert stage_counts.get(stg, 0) >= 1.0


@pytest.mark.parametrize(
    ("before", "during"),
    [
        ("queued", "processing"),
        ("processing", "processing"),
        ("ready", "ready"),
        ("partial", "partial"),
    ],
)
def test_meeting_without_results_is_processing_while_its_job_runs(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
    before: str,
    during: str,
) -> None:
    """Danh sách và bộ lọc phải thấy lần chạy đầu; cuộc họp có kết quả thì giữ nguyên (ADR 0004)."""
    meeting = sample_meeting_with_audio
    meeting.status = before
    enqueue_job(test_db, meeting_id=meeting.id)
    test_db.commit()
    seen: list[str | None] = []

    def observe(*args, **kwargs):
        seen.append(test_db.scalar(select(Meeting.status).where(Meeting.id == meeting.id)))
        return run_job(*args, **kwargs)

    monkeypatch.setattr("app.worker.runner.run_job", observe)
    assert run_worker_once(test_db, storage=test_storage, worker_id="w", backend="fake")
    assert seen == [during]
    test_db.refresh(meeting)
    assert meeting.status == "ready"


def test_a_new_stage_is_shown_at_once_and_the_rest_of_it_is_throttled(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Diarize chỉ báo lúc bắt đầu và gần xong: bỏ tín hiệu đầu thì màn hình ghi sai bước."""
    monkeypatch.setattr("app.worker.runner.PROGRESS_THROTTLE_SEC", 3600.0)
    job = enqueue_job(test_db, meeting_id=sample_meeting_with_audio.id)
    test_db.commit()
    seen: list[tuple[str | None, float, str | None]] = []

    def report(*args, on_progress, **kwargs):
        for stage, value in ((Stage.ASR, 1.0), (Stage.DIARIZE, 0.05), (Stage.DIARIZE, 0.5)):
            on_progress(stage, value)
            row = test_db.execute(
                select(Job.stage, Job.progress, Job.stage_status).where(Job.id == job.id)
            ).one()
            seen.append((row.stage, row.progress, (row.stage_status or {}).get("diarize")))
        return run_job(*args, on_progress=on_progress, **kwargs)

    monkeypatch.setattr("app.worker.runner.run_job", report)
    assert run_worker_once(test_db, storage=test_storage, worker_id="w", backend="fake")
    started = overall_progress(Stage.DIARIZE, 0.05)
    assert seen == [
        ("asr", overall_progress(Stage.ASR, 1.0), None),
        ("diarize", started, "running"),
        ("diarize", started, "running"),
    ]


def test_worker_run_empty_queue(
    test_db: Session,
    test_storage: Storage,
) -> None:
    """Khi hàng đợi không có job nào, run_worker_once trả về False."""
    ran = run_worker_once(
        test_db,
        storage=test_storage,
        worker_id="test-worker-1",
        backend="fake",
    )
    assert ran is False


def test_worker_job_extends_lease_with_heartbeat_over_3_minutes(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Job chạy với thời gian mô phỏng 3 phút (vượt quá lease 60s) vẫn giữ lease nhờ heartbeat."""
    # Mỗi stage giả chạy 0.2 s để có đủ nhịp heartbeat, không phụ thuộc tốc độ khởi động tiến trình.
    monkeypatch.setenv("FAKE_SCENARIO", "slow")
    monkeypatch.setenv("FAKE_STAGE_SLEEP_SEC", "0.2")
    base_time = datetime(2026, 10, 24, 10, 0, 0, tzinfo=UTC)
    current_fake_time = [base_time]

    def fake_clock() -> datetime:
        return current_fake_time[0]

    enqueue_job(test_db, meeting_id=sample_meeting_with_audio.id, now=base_time)
    test_db.commit()

    claimed = claim_job(test_db, worker_id="test-worker", now=base_time)
    assert claimed is not None

    heartbeat_count = [0]

    def on_stage_done_hook(stage, path):
        test_db.refresh(claimed)
        assert claimed.locked_until is not None
        assert claimed.locked_until.replace(tzinfo=UTC) > current_fake_time[0]

    original_run_job = run_job

    def intercept_run_job(*args, **kwargs):
        user_heartbeat = kwargs.get("on_heartbeat")

        def wrapped_heartbeat():
            heartbeat_count[0] += 1
            current_fake_time[0] += timedelta(seconds=30)
            if user_heartbeat:
                user_heartbeat()

        kwargs["on_heartbeat"] = wrapped_heartbeat
        kwargs["heartbeat_sec"] = 0.01
        return original_run_job(*args, **kwargs)

    monkeypatch.setattr("app.worker.runner.run_job", intercept_run_job)

    process_job(
        test_db,
        claimed,
        storage=test_storage,
        backend="fake",
        on_stage_done_callback=on_stage_done_hook,
        clock=fake_clock,
    )

    test_db.refresh(claimed)
    assert claimed.status == "succeeded"
    assert heartbeat_count[0] >= 6
    assert (current_fake_time[0] - base_time).total_seconds() >= 180


def test_worker_crashes_and_reaper_requeues(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
) -> None:
    """Worker chết không gửi heartbeat thì reaper thu hồi job và tăng attempt."""
    base_time = datetime(2026, 10, 24, 10, 0, 0, tzinfo=UTC)
    enqueue_job(test_db, meeting_id=sample_meeting_with_audio.id, now=base_time)
    test_db.commit()

    claimed = claim_job(test_db, worker_id="crashed-worker", now=base_time)
    assert claimed is not None
    assert claimed.attempt == 1
    assert claimed.locked_until.replace(tzinfo=UTC) == base_time + timedelta(seconds=60)

    # Worker chết, không có heartbeat nào. Thời gian trôi qua 65s (hết lease 60s)
    later = base_time + timedelta(seconds=65)
    reaped = reap_expired_jobs(test_db, now=later)
    assert len(reaped) == 1
    assert reaped[0].id == claimed.id

    test_db.refresh(claimed)
    assert claimed.status == "queued"
    assert claimed.attempt == 2
    assert claimed.locked_by is None
    assert claimed.locked_until is None


def test_worker_sigterm_releases_job_to_queued_without_incrementing_attempt(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RT-09: Khi worker nhận SIGTERM giữa chừng, stage dừng và job về queued."""
    base_time = datetime(2026, 10, 24, 10, 0, 0, tzinfo=UTC)
    enqueue_job(test_db, meeting_id=sample_meeting_with_audio.id, now=base_time)
    test_db.commit()

    claimed = claim_job(test_db, worker_id="sigterm-worker", now=base_time)
    assert claimed is not None
    assert claimed.attempt == 1

    sigterm_triggered = [False]

    def fake_sigterm_check() -> bool:
        return sigterm_triggered[0]

    def on_stage_done_hook(stage, path):
        if stage.value == "preprocess":
            sigterm_triggered[0] = True

    monkeypatch.setenv("FAKE_STAGE_SLEEP_SEC", "1")

    process_job(
        test_db,
        claimed,
        storage=test_storage,
        backend="fake",
        on_stage_done_callback=on_stage_done_hook,
        sigterm_check=fake_sigterm_check,
        now=base_time,
    )

    test_db.refresh(claimed)
    assert claimed.status == "queued"
    assert claimed.attempt == 1
    assert claimed.locked_by is None
    assert claimed.locked_until is None


def test_run_worker_loop_calls_reaper(monkeypatch: pytest.MonkeyPatch) -> None:
    """run_worker_loop định kỳ gọi reap_expired_jobs mỗi 30s."""
    reap_called = [0]

    def mock_reap(db, now=None):
        reap_called[0] += 1
        return []

    monkeypatch.setattr("app.worker.runner.reap_expired_jobs", mock_reap)
    monkeypatch.setattr("app.worker.runner.run_worker_once", lambda *args, **kwargs: False)

    loop_count = 0

    class FakeSessionLocal:
        def __enter__(self):
            return MagicMock()

        def __exit__(self, exc_type, exc_val, exc_tb):
            pass

    monkeypatch.setattr("app.db.session.get_session_factory", lambda: FakeSessionLocal)

    def mock_sleep(sec):
        nonlocal loop_count
        loop_count += 1
        if loop_count >= 2:
            raise KeyboardInterrupt()

    monkeypatch.setattr("time.sleep", mock_sleep)

    with pytest.raises(KeyboardInterrupt):
        run_worker_loop(poll_interval_sec=0.01, reaper_interval_sec=0.0)

    assert reap_called[0] >= 1


def _run_loop_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[dict]:
    """Chạy vòng lặp worker một lượt, trả các lần gọi nạp sẵn model."""
    calls: list[dict] = []
    called = threading.Event()

    def warm_up(**kwargs) -> bool:
        calls.append({**kwargs, "thread": threading.current_thread()})
        called.set()
        return True

    def stop(sec: float) -> None:
        called.wait(0.3)
        raise KeyboardInterrupt

    monkeypatch.setattr("signal.signal", lambda *args: None)
    monkeypatch.setattr("app.db.session.get_session_factory", lambda: nullcontext)
    monkeypatch.setattr("app.services.storage.get_storage", lambda: LocalStorage(base_dir=tmp_path))
    monkeypatch.setattr("app.worker.runner.reap_expired_jobs", lambda db: [])
    monkeypatch.setattr(
        "app.worker.runner.run_retention_cleanup", lambda *a, **kw: CleanupResult(0, 0, False)
    )
    monkeypatch.setattr("app.worker.runner.run_worker_once", lambda *a, **kw: False)
    monkeypatch.setattr("app.worker.runner.warm_up", warm_up)
    monkeypatch.setattr("app.worker.runner.time.sleep", stop)
    with pytest.raises(KeyboardInterrupt):
        run_worker_loop(worker_id="test-worker")
    return calls


def test_worker_loads_models_in_the_background_when_asked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """PIPELINE_WARM_UP=1: nạp model ngay lúc khởi động, không chặn vòng nhận job."""
    monkeypatch.setenv("PIPELINE_WARM_UP", "1")
    monkeypatch.setenv("PIPELINE_BACKEND", "real")
    (call,) = _run_loop_once(monkeypatch, tmp_path)
    assert call["thread"] is not threading.main_thread()
    assert call["thread"].daemon
    assert call["backend"] == "real"


@pytest.mark.parametrize(
    "env",
    [
        {"PIPELINE_BACKEND": "real"},
        {"PIPELINE_BACKEND": "real", "PIPELINE_WARM_UP": "0"},
        {"PIPELINE_BACKEND": "fake", "PIPELINE_WARM_UP": "1"},
    ],
)
def test_worker_does_not_load_models_by_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env: dict[str, str]
) -> None:
    monkeypatch.delenv("PIPELINE_WARM_UP", raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert _run_loop_once(monkeypatch, tmp_path) == []


def test_first_job_uses_the_same_env_as_the_warm_up(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Env khác nhau thì host thường trú bị thay, model vừa nạp sẵn thành vô ích."""
    monkeypatch.setenv("PIPELINE_WARM_UP", "1")
    monkeypatch.setenv("PIPELINE_BACKEND", "real")
    seen: list[dict] = []

    def fake_run_job(spec, **kwargs):
        seen.append(kwargs)
        raise PermanentPipelineError(ErrorCode.INTERNAL_ERROR, None, "dừng ở đây")

    monkeypatch.setattr("app.worker.runner.run_job", fake_run_job)
    enqueue_job(test_db, sample_meeting_with_audio.id)
    test_db.commit()
    assert run_worker_once(test_db, test_storage)

    (warm,) = _run_loop_once(monkeypatch, tmp_path)
    assert (warm["env"], warm["backend"]) == (seen[0]["env"], seen[0]["backend"])


def test_process_job_stops_when_lease_lost_without_writing_results(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BE-08: Reaper requeue và worker khác claim giữa chừng:
    worker cũ dừng trong 1 lần heartbeat và không ghi gì vào DB.
    """
    if not hasattr(os, "killpg"):
        monkeypatch.setattr("meeting_pipeline.runner._kill_group", lambda proc: proc.kill())

    base_time = datetime(2026, 10, 24, 10, 0, 0, tzinfo=UTC)
    enqueue_job(test_db, meeting_id=sample_meeting_with_audio.id, now=base_time)
    test_db.commit()

    claimed = claim_job(test_db, worker_id="worker-old", now=base_time)
    assert claimed is not None

    def on_stage_done_hook(stage, path):
        if stage.value == "preprocess":
            # Giả lập lease hết hạn, reaper thu hồi và worker-new claim
            reaped = reap_expired_jobs(test_db, now=base_time + timedelta(seconds=70))
            assert len(reaped) == 1
            claimed_new = claim_job(
                test_db, worker_id="worker-new", now=base_time + timedelta(seconds=70)
            )
            assert claimed_new is not None
            assert claimed_new.locked_by == "worker-new"

    process_job(
        test_db,
        claimed,
        storage=test_storage,
        backend="fake",
        on_stage_done_callback=on_stage_done_hook,
        now=base_time,
    )

    # Worker cũ dừng lại và không ghi đè gì vào DB
    test_db.refresh(claimed)
    assert claimed.locked_by == "worker-new"
    # Meeting không chuyển sang ready hay failed bởi worker-old
    test_db.refresh(sample_meeting_with_audio)
    assert sample_meeting_with_audio.status != "ready"


@pytest.mark.parametrize("audio_removed", [False, True])
def test_rt14_regenerate_summary_from_edited_transcript(
    test_db: Session,
    sample_meeting_with_audio: Meeting,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
    audio_removed: bool,
) -> None:
    """RT-14: Tạo lại tóm tắt từ transcript đã sửa (BE-10).

    1. Chạy với FAKE_SCENARIO=summary_fail -> meeting chuyển partial, transcript đã lưu.
    2. Người dùng sửa transcript (text, speaker display_name).
    3. Tạo job retry với from_stage=summarize, chạy FAKE_SCENARIO=ok.
    4. Meeting chuyển ready, ASR không chạy lại.
    5. File transcript override chứa text và speaker display_name đã sửa.
    6. Kiểm tra trường hợp người dùng đã sửa summary: giữ bản của user, cập nhật ai_content.
    """
    meeting = sample_meeting_with_audio
    monkeypatch.setenv("FAKE_SCENARIO", "summary_fail")

    # 1. Chạy lần đầu với lỗi summarize
    initial_job = enqueue_job(test_db, meeting_id=meeting.id, max_attempts=3)
    test_db.commit()

    ran_1 = run_worker_once(
        test_db,
        storage=test_storage,
        worker_id="worker-1",
        backend="fake",
    )
    assert ran_1 is True

    test_db.refresh(meeting)
    assert meeting.status == "partial"
    test_db.refresh(initial_job)
    assert initial_job.status == "failed"

    # Transcript đã được persist đầy đủ
    segments = (
        test_db.execute(
            select(Segment).where(Segment.meeting_id == meeting.id).order_by(Segment.idx)
        )
        .scalars()
        .all()
    )
    assert len(segments) > 0

    speakers = (
        test_db.execute(select(Speaker).where(Speaker.meeting_id == meeting.id)).scalars().all()
    )
    assert len(speakers) > 0

    # 2. Người dùng chỉnh sửa transcript: sửa text phân đoạn 0 và display_name speaker 0
    edited_text = "Nội dung phân đoạn đã được người dùng chỉnh sửa cho RT-14."
    segments[0].text = edited_text
    edited_speaker_name = "Chị Lan Quản Lý Dự Án"
    speakers[0].display_name = edited_speaker_name
    test_db.commit()

    # Retention có thể đã xóa audio; summarize vẫn phải dùng được transcript đã lưu.
    if audio_removed:
        test_storage.get_audio_path(meeting.id, "wav").unlink()
        meeting.audio_path = None
        test_db.commit()

    # 3. Retry với from_stage=summarize và kịch bản ok
    monkeypatch.setenv("FAKE_SCENARIO", "ok")
    retry_job = enqueue_job(
        test_db,
        meeting_id=meeting.id,
        from_stage="summarize",
        max_attempts=3,
    )
    # Khởi tạo trạng thái các stage trước là succeeded giống như endpoint POST /meetings/{id}/jobs
    retry_job.stage_status = {
        "preprocess": "succeeded",
        "vad": "succeeded",
        "asr": "succeeded",
        "diarize": "succeeded",
        "merge": "succeeded",
        "summarize": "queued",
    }
    test_db.commit()

    ran_2 = run_worker_once(
        test_db,
        storage=test_storage,
        worker_id="worker-2",
        backend="fake",
    )
    assert ran_2 is True

    # 4. Xác minh meeting từ partial -> ready
    test_db.refresh(meeting)
    assert meeting.status == "ready"
    test_db.refresh(retry_job)
    assert retry_job.status == "succeeded"
    assert retry_job.stage_status["asr"] == "succeeded"
    assert retry_job.stage_status["summarize"] == "succeeded"

    # 5. Xác minh file transcript override trên đĩa chứa text và speaker display_name đã sửa
    override_file = (
        Path(test_storage.base_dir)
        / "artifacts"
        / meeting.id
        / retry_job.id
        / "transcript_override.json"
    )
    assert override_file.is_file()
    override_data = json.loads(override_file.read_text(encoding="utf-8"))
    assert override_data["segments"][0]["text"] == edited_text
    matched_spk = next(s for s in override_data["speakers"] if s["label"] == speakers[0].label)
    assert matched_spk["display_name"] == edited_speaker_name

    # Summary đã được lưu trong DB
    summary = test_db.execute(
        select(Summary).where(Summary.meeting_id == meeting.id)
    ).scalar_one_or_none()
    assert summary is not None
    assert summary.status == "ready"
    assert summary.content is not None
    assert summary.ai_content is not None

    # 6. Kiểm tra trường hợp người dùng đã sửa summary:
    # Người dùng chỉnh sửa overview của summary
    user_edited_overview = "Tóm tắt tổng quan đã được biên tập bởi người dùng."
    summary.content = dict(summary.content)
    summary.content["overview"] = user_edited_overview
    test_db.commit()

    # Retry lại summarize lần nữa
    retry_job_3 = enqueue_job(
        test_db,
        meeting_id=meeting.id,
        from_stage="summarize",
        max_attempts=3,
    )
    retry_job_3.stage_status = {
        "preprocess": "succeeded",
        "vad": "succeeded",
        "asr": "succeeded",
        "diarize": "succeeded",
        "merge": "succeeded",
        "summarize": "queued",
    }
    test_db.commit()

    ran_3 = run_worker_once(
        test_db,
        storage=test_storage,
        worker_id="worker-3",
        backend="fake",
    )
    assert ran_3 is True

    test_db.refresh(summary)
    # Bản của người dùng được bảo toàn
    assert summary.content["overview"] == user_edited_overview
    # Bản AI mới được lưu trong ai_content
    assert summary.ai_content["overview"] != user_edited_overview
    # Trạng thái thể hiện is_edited = True
    assert summary.content != summary.ai_content


def test_worker_fallback_artifacts_use_storage_dir_not_relative_appdata(
    test_db: Session,
    sample_user: User,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Khi storage không có base_dir, worker ghi artifacts vào STORAGE_DIR chứ không ./appdata."""
    from app.core.config import get_settings

    isolated_cwd = tmp_path / "cwd"
    isolated_cwd.mkdir()
    monkeypatch.chdir(isolated_cwd)

    storage_root = tmp_path / "custom_storage"
    storage_root.mkdir()
    monkeypatch.setenv("STORAGE_DIR", str(storage_root))
    get_settings.cache_clear()

    class _FakeStorageNoBaseDir:
        def resolve_audio_file(self, meeting_id: str, audio_path: str | None) -> Path | None:
            return LocalStorage(base_dir=storage_root).resolve_audio_file(meeting_id, audio_path)

        def get_audio_path(self, meeting_id: str, extension: str) -> Path:
            audio_dir = storage_root / "audio" / meeting_id
            audio_dir.mkdir(parents=True, exist_ok=True)
            audio_file = audio_dir / f"original.{extension.lstrip('.')}"
            if not audio_file.exists():
                audio_file.write_bytes(b"RIFF....WAVEfmt ....")
            return audio_file

        def save_upload(self, meeting_id: str, extension: str, stream):
            raise NotImplementedError

        def delete_meeting_files(self, meeting_id: str) -> None:
            return None

    fake_storage = _FakeStorageNoBaseDir()
    assert not hasattr(fake_storage, "base_dir")

    meeting_id = str(uuid.uuid4())
    fake_storage.get_audio_path(meeting_id, "wav")
    meeting = Meeting(
        id=meeting_id,
        owner_id=sample_user.id,
        title="Cuộc họp kiểm tra STORAGE_DIR fallback",
        source="upload",
        status="queued",
        duration_sec=60.0,
        audio_path=f"audio/{meeting_id}/original.wav",
        audio_sha256="fakehash",
        version=1,
    )
    test_db.add(meeting)
    job = enqueue_job(test_db, meeting_id=meeting.id)
    test_db.commit()

    try:
        ran = run_worker_once(
            test_db,
            storage=fake_storage,
            worker_id="fallback-worker",
            backend="fake",
        )
        assert ran is True
        expected_workdir = storage_root / "artifacts" / meeting.id / job.id
        assert (expected_workdir / "job.json").is_file()
        assert (expected_workdir / "summary.json").is_file()
        assert not (isolated_cwd / "appdata").exists()
    finally:
        get_settings.cache_clear()
