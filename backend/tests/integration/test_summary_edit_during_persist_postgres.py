"""Bản sửa tóm tắt lưu trong lúc worker ghi tóm tắt mới không được mất (BE-10, BE-16).

C review #97 ngày 2026-12-04 trên PostgreSQL 16. `PUT /summary` dùng UPDATE có điều kiện theo
`version`, còn `persist_summary` đọc bản tóm tắt, quyết định "người dùng đã sửa chưa" theo
`content != ai_content`, rồi ghi `content` mà không khóa hàng và không kiểm hay tăng `version`.
Nếu bản sửa commit giữa lúc worker đọc và lúc worker ghi, worker ghi đè `content` bằng bản AI;
`version` vẫn là của bản sửa nên giao diện không biết bản sửa đã mất.

Test ép đúng thứ tự đó bằng cách dừng worker ngay sau câu SELECT bảng `summaries` và gửi bản sửa
trong lúc dừng. Khe thời gian thật rất hẹp (giữa SELECT và lần flush kế tiếp), nhưng không có gì
ngăn nó. Bản sửa nào cũng được: worker khóa hàng (bản sửa đợi rồi áp lên sau), hoặc worker kiểm
`version` khi ghi; điều kiện là cuối cùng bản sửa của người dùng còn.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import perf_counter, sleep

import pytest
from fastapi.testclient import TestClient
from meeting_pipeline.schemas import SummaryOutput
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.edit_event import EditEvent
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.worker.persister import persist_summary


def _artifact(path: Path, overview: str) -> Path:
    path.write_text(
        SummaryOutput(
            status="ready",
            model="fake-llm",
            prompt_version="v1",
            overview=overview,
        ).model_dump_json(),
        encoding="utf-8",
    )
    return path


def _job(db: Session, meeting_id: str, status: str) -> Job:
    job = Job(
        id=str(uuid.uuid4()),
        meeting_id=meeting_id,
        status=status,
        stage="summarize",
        stage_status={},
        progress=1.0 if status == "succeeded" else 0.9,
        attempt=1,
        max_attempts=3,
    )
    db.add(job)
    db.commit()
    return job


def _wait_for_summary_lock(db: Session, future) -> None:
    """Quan sát request thật sự chờ khóa, không đoán thứ tự bằng sleep cố định."""
    deadline = perf_counter() + 3
    with db.get_bind().connect().execution_options(isolation_level="AUTOCOMMIT") as monitor:
        while perf_counter() < deadline:
            assert not future.done(), "Request sửa kết thúc trước khi đợi khóa summary."
            waiting = monitor.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND wait_event_type = 'Lock' AND query ILIKE '%summaries%' "
                    "AND cardinality(pg_blocking_pids(pid)) > 0"
                )
            )
            if waiting:
                return
            sleep(0.01)
    raise AssertionError("Không quan sát được request đợi khóa summary.")


@pytest.fixture
def summary_case(db_session: Session, tmp_path: Path):
    """Dữ liệu tổng hợp và job mới, dùng chung cho hai thứ tự tranh chấp."""
    user = User(
        id=str(uuid.uuid4()),
        email=f"summary-race-{uuid.uuid4().hex[:8]}@example.com",
        display_name="Race",
        password_hash="x",
    )
    db_session.add(user)
    db_session.commit()
    meeting = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user.id,
        title="Họp có tóm tắt",
        source="upload",
        status="ready",
        version=1,
    )
    speaker = Speaker(
        id=str(uuid.uuid4()),
        meeting_id=meeting.id,
        label="SPEAKER_00",
        default_name="Người nói 1",
        display_name="Người nói 1",
        version=1,
    )
    db_session.add_all([meeting, speaker])
    db_session.commit()
    db_session.add(
        Segment(
            id=str(uuid.uuid4()),
            meeting_id=meeting.id,
            speaker_id=speaker.id,
            idx=0,
            start_sec=0.0,
            end_sec=1.0,
            text="xin chào",
            ai_text="xin chào",
            ai_speaker_id=speaker.id,
            version=1,
        )
    )
    db_session.commit()

    # Lần tóm tắt đầu: content == ai_content, version 1.
    first = _job(db_session, meeting.id, "succeeded")
    persist_summary(db_session, meeting.id, first.id, _artifact(tmp_path / "s1.json", "AI cũ"))
    db_session.commit()
    rerun = _job(db_session, meeting.id, "running")
    return user, meeting.id, rerun.id


def test_a_summary_edit_saved_while_the_worker_writes_a_new_summary_is_kept(
    db_session: Session, tmp_path: Path, summary_case
) -> None:
    """Worker giữ khóa trước: bản sửa cũ nhận 409 rồi lưu lại bằng phiên bản mới."""
    user, meeting_id, rerun_id = summary_case

    engine = db_session.get_bind()
    app = create_app()

    def independent_session():
        session = Session(engine)
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = independent_session
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app, raise_server_exceptions=False)

    worker_read = Event()
    allow_worker = Event()
    worker = Session(engine)
    original_execute = worker.execute

    def execute_then_pause(statement, *args, **kwargs):
        result = original_execute(statement, *args, **kwargs)
        if not worker_read.is_set() and "FROM summaries" in str(statement):
            worker_read.set()
            if not allow_worker.wait(timeout=10):
                raise TimeoutError("Không nhận được tín hiệu cho worker ghi tiếp.")
        return result

    worker.execute = execute_then_pause  # type: ignore[method-assign]
    artifact = _artifact(tmp_path / "s2.json", "AI mới")

    def run_worker() -> None:
        persist_summary(worker, meeting_id, rerun_id, artifact)
        worker.commit()

    base = f"/api/v1/meetings/{meeting_id}/summary"
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            future = pool.submit(run_worker)
            assert worker_read.wait(timeout=5), "Worker không tới câu đọc bảng summaries."
            stored = client.get(base).json()
            # Gửi bản sửa ở luồng riêng: nếu worker giữ khóa hàng thì request này phải đợi.
            put_future = pool.submit(
                client.put,
                base,
                json={
                    "content": {**stored["content"], "overview": "Người dùng đã sửa"},
                    "version": stored["version"],
                },
            )
            _wait_for_summary_lock(db_session, put_future)
            allow_worker.set()
            future.result(timeout=10)
            edited = put_future.result(timeout=10)
            assert edited.status_code == 409, edited.text[:300]
            assert edited.json()["error"]["code"] == "VERSION_CONFLICT"
            assert edited.json()["error"]["details"]["current"]["version"] == 2
            assert client.get(base).json()["content"]["overview"] == "AI mới"
            edited = client.put(
                base,
                json={
                    "content": {**stored["content"], "overview": "Người dùng đã sửa"},
                    "version": 2,
                },
            )
        finally:
            allow_worker.set()
            worker.close()
            client.close()
            app.dependency_overrides.clear()

    assert edited.status_code == 200, edited.text[:300]
    db_session.expire_all()
    summary = db_session.execute(
        select(Summary).where(Summary.meeting_id == meeting_id)
    ).scalar_one()
    assert summary.ai_content["overview"] == "AI mới"
    assert summary.content["overview"] == "Người dùng đã sửa", (
        f"Bản sửa bị ghi đè; version={summary.version}, content={summary.content['overview']!r}"
    )
    assert summary.version == 3
    assert len(db_session.scalars(select(EditEvent)).all()) == 1
