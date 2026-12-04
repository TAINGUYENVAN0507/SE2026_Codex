"""Giới hạn độc lập cho SQL trong các test PostgreSQL có nhiều kết nối (VT-018)."""

from collections.abc import Generator

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

CONCURRENT_TEST_MODULES = {
    "test_rerun_in_progress_postgres.py",
    "test_idempotency_payload_postgres.py",
    "test_meeting_lock_runbook.py",
    "test_summary_edit_during_persist_postgres.py",
    "test_summary_persist_runbook.py",
    "test_lock_metrics_postgres.py",
}


@pytest.fixture(autouse=True)
def postgres_statement_deadline(request) -> Generator[None, None, None]:
    """Dù code bỏ lock_timeout, SQL vẫn phải lỗi trong 3 giây và nhả thread test.

    future.result(timeout=...) không dừng thread, còn ThreadPoolExecutor.__exit__
    vẫn đợi thread đó. statement_timeout riêng của test bảo đảm cả bước cleanup
    kết thúc; giá trị 3 giây lớn hơn các lock_timeout đang được kiểm chứng.
    """
    if request.path.name not in CONCURRENT_TEST_MODULES:
        yield
        return

    def bound_statement(connection, cursor, statement, parameters, context, executemany):
        if connection.dialect.name == "postgresql":
            cursor.execute("SET LOCAL statement_timeout = '3s'")

    event.listen(Engine, "before_cursor_execute", bound_statement)
    try:
        yield
    finally:
        event.remove(Engine, "before_cursor_execute", bound_statement)
