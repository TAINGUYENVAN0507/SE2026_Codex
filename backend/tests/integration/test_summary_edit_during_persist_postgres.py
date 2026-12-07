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
from app.db.models.action_item import ActionItem
from app.db.models.edit_event import EditEvent
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.worker.persister import persist_summary

pytestmark = pytest.mark.pg_concurrent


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


@pytest.mark.parametrize("entity", ["summary", "action-item"])
def test_an_edit_committed_before_the_worker_write_is_kept(
    db_session: Session, tmp_path: Path, summary_case, entity: str
) -> None:
    """Ép bản sửa commit sau khi worker chọn dữ liệu nhưng trước khi ghi/xóa."""
    user, meeting_id, rerun_id = summary_case
    item_id = str(uuid.uuid4())
    if entity == "action-item":
        db_session.add(
            ActionItem(
                id=item_id,
                meeting_id=meeting_id,
                description="AI cũ",
                source="ai",
                status="open",
                version=1,
                evidence_segment_ids=[],
                needs_review=False,
                ai_original={"description": "AI cũ"},
            )
        )
        db_session.commit()
    app = create_app()
    engine = db_session.get_bind()

    def independent_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = independent_session
    app.dependency_overrides[get_current_user] = lambda: user
    selected, allow_write = Event(), Event()
    table = "summaries" if entity == "summary" else "action_items"
    artifact = _artifact(tmp_path / "new.json", "AI mới")

    def run_worker():
        with Session(engine) as worker:
            execute = worker.execute

            def pause(statement, *args, **kwargs):
                # Khóa tóm tắt phải được lấy sau bản sửa; action item cần tái hiện
                # đúng lỗi chọn version=1 rồi xóa theo id trong code cũ.
                target = f"FROM {table}" in str(statement) and not selected.is_set()
                before_write = entity == "summary" or getattr(statement, "is_delete", False)
                if target and before_write:
                    selected.set()
                    assert allow_write.wait(timeout=5)
                result = execute(statement, *args, **kwargs)
                if target and not before_write:
                    selected.set()
                    assert allow_write.wait(timeout=5)
                return result

            worker.execute = pause
            persist_summary(worker, meeting_id, rerun_id, artifact)

    with TestClient(app, raise_server_exceptions=False) as client, ThreadPoolExecutor(1) as pool:
        future = pool.submit(run_worker)
        try:
            assert selected.wait(timeout=5)
            base = f"/api/v1/meetings/{meeting_id}"
            if entity == "summary":
                response = client.put(
                    f"{base}/summary",
                    json={
                        "content": {"overview": "Bản sửa", "key_points": [], "decisions": []},
                        "version": 1,
                    },
                )
            else:
                response = client.patch(
                    f"{base}/action-items/{item_id}",
                    json={"description": "Bản sửa", "version": 1},
                )
            assert response.status_code == 200, response.text
        finally:
            allow_write.set()
        future.result(timeout=10)
    db_session.expire_all()
    if entity == "summary":
        summary = db_session.scalar(select(Summary).where(Summary.meeting_id == meeting_id))
        assert summary.content["overview"] == "Bản sửa"
        assert summary.ai_content["overview"] == "AI mới"
        assert summary.version == 2
    else:
        item = db_session.get(ActionItem, item_id)
        assert item is not None, "Worker đã xóa công việc vừa được sửa từ version 1 lên 2."
        assert item.description == "Bản sửa" and item.version == 2
    assert len(db_session.scalars(select(EditEvent)).all()) == 1


def test_the_worker_delete_waits_for_an_uncommitted_edit_and_then_keeps_it(
    db_session: Session, tmp_path: Path, summary_case
) -> None:
    """Bản sửa công việc đang giữ khóa hàng khi worker xóa: worker đợi rồi bỏ qua hàng đó.

    C, 2026-12-07, sau #100. Test của B dừng worker trước câu DELETE nên bản sửa đã commit
    khi DELETE chạy. Ở đây bản sửa (UPDATE version 1 → 2, như PATCH) chưa commit lúc DELETE
    chạy, nên DELETE phải đợi khóa. Sau khi bản sửa commit, PostgreSQL kiểm lại điều kiện
    `version = 1` trên hàng mới (READ COMMITTED) và bỏ qua nó. Cách cũ chọn id trước rồi xóa
    theo id thì vẫn xóa, vì điều kiện còn lại chỉ là id.
    """
    _, meeting_id, rerun_id = summary_case
    edited_id, untouched_id = str(uuid.uuid4()), str(uuid.uuid4())
    for item_id in (edited_id, untouched_id):
        db_session.add(
            ActionItem(
                id=item_id,
                meeting_id=meeting_id,
                description="AI cũ",
                source="ai",
                status="open",
                version=1,
                evidence_segment_ids=[],
                needs_review=False,
                ai_original={"description": "AI cũ"},
            )
        )
    db_session.commit()
    engine = db_session.get_bind()
    artifact = _artifact(tmp_path / "new.json", "AI mới")

    def run_worker() -> None:
        with Session(engine) as worker:
            persist_summary(worker, meeting_id, rerun_id, artifact)

    with engine.connect() as edit, ThreadPoolExecutor(1) as pool:
        edit.execute(
            text(
                "UPDATE action_items SET description = 'Bản sửa', version = version + 1 "
                "WHERE id = :id AND version = 1"
            ),
            {"id": edited_id},
        )
        future = pool.submit(run_worker)
        try:
            deadline = perf_counter() + 3
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as monitor:
                while True:
                    assert not future.done(), "Worker xong trước khi đợi khóa action item."
                    waiting = monitor.scalar(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname = current_database() AND wait_event_type = 'Lock' "
                            "AND query ILIKE '%action_items%' "
                            "AND cardinality(pg_blocking_pids(pid)) > 0"
                        )
                    )
                    if waiting:
                        break
                    assert perf_counter() < deadline, "Không thấy worker đợi khóa action item."
                    sleep(0.01)
            edit.commit()
        finally:
            edit.rollback()
        future.result(timeout=10)

    db_session.expire_all()
    edited = db_session.get(ActionItem, edited_id)
    assert edited is not None, "Worker đợi xong rồi vẫn xóa công việc vừa sửa lên version 2."
    assert edited.description == "Bản sửa" and edited.version == 2
    assert db_session.get(ActionItem, untouched_id) is None, "Công việc AI chưa sửa phải bị thay."
