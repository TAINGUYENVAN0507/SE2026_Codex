"""Đối chiếu từng phản hồi lưu với audit khi 20 bản sửa tranh chấp với worker."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models.action_item import ActionItem
from app.db.models.edit_event import EditEvent
from app.db.models.summary import Summary
from app.db.session import get_db
from app.main import create_app
from app.worker.persister import persist_summary
from tests.integration.test_summary_edit_during_persist_postgres import (
    _artifact,
    summary_case,  # noqa: F401
)

pytestmark = pytest.mark.pg_concurrent


@pytest.mark.parametrize("run", range(1, 21))
def test_parallel_edits_are_audited_and_preserved(
    db_session: Session, tmp_path: Path, request: pytest.FixtureRequest, run: int
) -> None:
    user, meeting_id, rerun_id = request.getfixturevalue("summary_case")
    engine = db_session.get_bind()
    items = [
        ActionItem(meeting_id=meeting_id, source="ai", description=f"Bản sửa cũ {i}", version=2)
        for i in range(10)
    ]
    untouched = ActionItem(meeting_id=meeting_id, source="ai", description="Chưa sửa", version=1)
    db_session.add_all([*items, untouched])
    db_session.commit()
    item_ids = [item.id for item in items]
    untouched_id = untouched.id
    artifact = _artifact(tmp_path / "new.json", "AI mới")
    start = Barrier(21, timeout=10)
    base = f"/api/v1/meetings/{meeting_id}"

    def independent_session():
        with Session(engine) as session:
            yield session

    def save(kind, index):
        request_id = f"case-{run}-{kind}-{index}"
        body = f"Bản sửa {kind} {index}"
        start.wait()
        if kind == "summary":
            response = client.put(
                f"{base}/summary",
                json={
                    "version": 1,
                    "content": {"overview": body, "key_points": [], "decisions": []},
                },
                headers={"X-Request-ID": request_id},
            )
        else:
            response = client.patch(
                f"{base}/action-items/{item_ids[index]}",
                json={"version": 2, "description": body},
                headers={"X-Request-ID": request_id},
            )
        return request_id, kind, index, body, response

    def run_worker():
        start.wait()
        with Session(engine) as worker:
            persist_summary(worker, meeting_id, rerun_id, artifact)

    app = create_app()
    app.dependency_overrides[get_db] = independent_session
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app, raise_server_exceptions=False) as client, ThreadPoolExecutor(21) as pool:
        worker = pool.submit(run_worker)
        edits = [
            pool.submit(save, kind, index)
            for kind in ("summary", "action_item")
            for index in range(10)
        ]
        results = [edit.result(timeout=15) for edit in edits]
        worker.result(timeout=15)

    counts = Counter(result[-1].status_code for result in results)
    print(json.dumps({"run": run, **{str(code): counts[code] for code in (200, 409, 503, 500)}}))
    db_session.expire_all()
    saved_summary = db_session.scalars(
        select(Summary).where(Summary.meeting_id == meeting_id)
    ).one()
    events = db_session.scalars(select(EditEvent).where(EditEvent.meeting_id == meeting_id)).all()
    assert Counter(event.request_id for event in events) == Counter(
        request_id for request_id, _, _, _, response in results if response.status_code == 200
    )
    accepted_summaries = []
    for _, kind, index, body, response in results:
        if kind == "action_item":
            assert response.status_code == 200, response.text
            item = db_session.get(ActionItem, item_ids[index])
            assert item is not None and item.version == 3 and item.description == body
        elif response.status_code == 200:
            accepted_summaries.append((response.json()["version"], body))
        else:
            assert response.status_code == 409, response.text
            error = response.json()["error"]
            assert error["code"] == "VERSION_CONFLICT"
            assert error["details"]["current"]["version"] > 1

    assert db_session.get(ActionItem, untouched_id) is None
    assert saved_summary.ai_content["overview"] == "AI mới"
    if accepted_summaries:
        version, overview = max(accepted_summaries)
        assert saved_summary.version == version and saved_summary.content["overview"] == overview
    else:
        assert saved_summary.version == 2 and saved_summary.content["overview"] == "AI mới"
