"""Hàng đã nạp trước đó phải được đọc lại lúc worker lấy khóa (VT-018)."""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.summary import Summary
from app.worker.persister import persist_summary
from tests.integration.test_summary_edit_during_persist_postgres import (
    _artifact,
    summary_case,  # noqa: F401
)


def test_worker_refreshes_a_preloaded_summary_before_deciding_whether_to_preserve_it(
    db_session: Session, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    _, meeting_id, rerun_id = request.getfixturevalue("summary_case")
    statement = select(Summary).where(Summary.meeting_id == meeting_id)
    with Session(db_session.get_bind()) as worker:
        cached = worker.scalars(statement).one()
        with Session(db_session.get_bind()) as editor:
            edited = editor.scalars(statement.with_for_update()).one()
            edited.content = {**edited.content, "overview": "Bản sửa vừa lưu"}
            edited.version += 1
            editor.commit()

        assert cached.content["overview"] == "AI cũ"
        persist_summary(worker, meeting_id, rerun_id, _artifact(tmp_path / "new.json", "AI mới"))

    saved = db_session.scalars(statement).one()
    assert saved.content["overview"] == "Bản sửa vừa lưu"
    assert saved.ai_content["overview"] == "AI mới"
    assert saved.version == 2
