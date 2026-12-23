"""PRIV-10: lỗi bất ngờ trên máy chủ thật không in dữ liệu người dùng ra log.

Chạy uvicorn thật, vì uvicorn có handler riêng: log bắt được trong pytest không thấy dòng này.
"""

import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import httpx
import pytest

from tests.privacy.test_privacy_access_log import _get_free_port, _wait_for_server

USER_TEXT = "CANARY_LOI_MAY_CHU_c41f"

# Chuỗi canary đến từ request, nên nếu có trong log thì đó là dữ liệu người dùng bị in ra.
FAILING_APP = """
    from sqlalchemy import create_engine, text
    from app.main import create_app

    app = create_app()
    engine = create_engine("sqlite://")

    @app.post("/fail/{kind}")
    def fail(kind: str, body: dict):
        if kind == "message":
            raise RuntimeError(body["text"])
        with engine.connect() as connection:
            connection.execute(text("insert into missing (body) values (:text)"), body)
"""


@pytest.mark.parametrize(
    ("kind", "error"), [("message", "RuntimeError"), ("database", "OperationalError")]
)
def test_priv10_unexpected_error_logs_type_and_place_only(
    tmp_path: Path, kind: str, error: str
) -> None:
    (tmp_path / "failing_app.py").write_text(textwrap.dedent(FAILING_APP), encoding="utf-8")
    port = _get_free_port()
    backend = Path(__file__).resolve().parents[2]
    log_path = tmp_path / "server.log"
    with log_path.open("wb") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "failing_app:app"]
            + ["--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
            cwd=backend,
            env={**os.environ, "PYTHONPATH": f"{tmp_path}{os.pathsep}{backend}"},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_for_server(port)
            url = f"http://127.0.0.1:{port}/fail/{kind}"
            response = httpx.post(url, json={"text": USER_TEXT}, timeout=5.0)
            time.sleep(0.2)
        finally:
            server.terminate()
            server.wait(timeout=10)

    assert response.status_code == 500
    assert USER_TEXT not in response.text
    written = log_path.read_text(encoding="utf-8")
    assert USER_TEXT not in written
    entries = [json.loads(line) for line in written.splitlines() if line.startswith("{")]
    failure = next(entry for entry in entries if entry.get("exception_type"))
    assert failure["exception_type"] == error
    assert failure["exception_at"].startswith("failing_app.py:")
