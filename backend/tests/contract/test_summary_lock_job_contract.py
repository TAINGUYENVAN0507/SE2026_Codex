"""Hợp đồng trạng thái job phải công bố lý do lên lịch thử lại."""

import json
from datetime import UTC, datetime

from app.api.v1.jobs import serialize_job
from app.db.models.job import Job
from tests.contract.test_error_codes import get_contracts_root


def test_job_status_documents_the_summary_lock_timeout() -> None:
    openapi = json.loads((get_contracts_root() / "openapi.json").read_text(encoding="utf-8"))
    operation = openapi["paths"]["/api/v1/jobs/{job_id}"]["get"]
    assert "SUMMARY_LOCK_TIMEOUT" in operation["description"]
    assert "retry_scheduled" in operation["description"]
    assert openapi["components"]["schemas"]["JobErrorOut"]["properties"]["code"]["type"] == "string"


def test_job_status_exposes_a_retry_even_when_the_next_attempt_is_the_last() -> None:
    now = datetime(2026, 12, 7, tzinfo=UTC)
    job = Job(
        id="test-job",
        meeting_id="test-meeting",
        status="retry_scheduled",
        stage="summarize",
        attempt=3,
        max_attempts=3,
        progress=1.0,
        next_run_at=now,
        error_code="SUMMARY_LOCK_TIMEOUT",
        error_message="Hết hạn chờ khóa cơ sở dữ liệu khi lưu tóm tắt.",
        created_at=now,
    )
    result = serialize_job(job)
    assert result.status == "retry_scheduled"
    assert result.next_run_at == now
    assert result.error is not None
    assert result.error.code == "SUMMARY_LOCK_TIMEOUT"
    assert result.error.stage == "summarize"
    assert result.error.retryable

    job.status = "failed"
    failed = serialize_job(job)
    assert failed.error is not None
    assert not failed.error.retryable
