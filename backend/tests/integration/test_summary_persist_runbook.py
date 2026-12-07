"""Thử từng bước điều tra bản sửa tóm tắt sau rerun bằng dữ liệu tổng hợp (BE-19)."""

import json
import logging
from pathlib import Path
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.logging import JSONLogFormatter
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


def test_runbook_verifies_summary_content_version_event_and_audit(
    db_session: Session, tmp_path: Path, request, caplog
) -> None:
    """Chỉ xuất thời lượng và kết quả so sánh; không đưa nội dung hoặc audit payload vào log."""
    caplog.set_level(logging.INFO)
    user, meeting_id, rerun_id = request.getfixturevalue("summary_case")
    timings = {}

    def measure(name, operation):
        started = perf_counter()
        result = operation()
        timings[name] = round((perf_counter() - started) * 1000, 3)
        return result

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    url = f"/api/v1/meetings/{meeting_id}/summary"
    canary = "CANARY_SUMMARY_EDIT_20261204"
    with TestClient(app) as client:
        stored = measure("get_summary_ms", lambda: client.get(url)).json()
        edited = measure(
            "save_edit_ms",
            lambda: client.put(
                url,
                json={
                    "content": {**stored["content"], "overview": canary},
                    "version": stored["version"],
                },
            ),
        )
        assert edited.status_code == 200 and edited.json()["version"] == 2

        def inspect_database():
            return db_session.execute(
                text(
                    "SELECT version, content = ai_content AS matches_ai "
                    "FROM summaries WHERE meeting_id = :mid"
                ),
                {"mid": meeting_id},
            ).one()

        before = measure("sql_before_ms", inspect_database)
        assert before.version == 2 and before.matches_ai is False
        artifact = _artifact(tmp_path / "rerun.json", "AI mới")
        measure(
            "persist_rerun_ms", lambda: persist_summary(db_session, meeting_id, rerun_id, artifact)
        )
        after = measure("sql_after_ms", inspect_database)
        assert after.version == 2 and after.matches_ai is False
        current = client.get(url).json()
        assert current["content"]["overview"] == canary
        assert current["ai_content"]["overview"] == "AI mới"

    def audit_matches():
        events = db_session.scalars(
            select(EditEvent)
            .where(EditEvent.meeting_id == meeting_id, EditEvent.entity_type == "summary")
            .order_by(EditEvent.created_at.desc())
        ).all()
        summary = db_session.scalar(select(Summary).where(Summary.meeting_id == meeting_id))
        assert len(events) == 1
        assert events[0].entity_version_after == summary.version == 2
        assert events[0].after["content"] == summary.content
        return len(events)

    audit_count = measure("confirm_audit_ms", audit_matches)

    def find_event():
        events = [
            record
            for record in caplog.records
            if getattr(record, "event", None) == "summary_persisted"
            and getattr(record, "job_id", None) == rerun_id
        ]
        assert len(events) == 1
        formatted = JSONLogFormatter().format(events[0])
        assert canary not in formatted and "AI mới" not in formatted
        event = json.loads(formatted)
        assert event["summary_version"] == 2
        assert event["user_edits_preserved"] is True
        assert event["content_changed"] is False
        return event["event"]

    event_name = measure("find_persist_event_ms", find_event)
    print(
        "SUMMARY_RUNBOOK_MEASUREMENT="
        + json.dumps(
            {
                "timings_ms": timings,
                "summary_version": after.version,
                "content_matches_ai": after.matches_ai,
                "audit_count": audit_count,
                "event": event_name,
                "user_edit_preserved": True,
            }
        )
    )
