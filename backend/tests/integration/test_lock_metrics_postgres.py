"""Counter hết hạn khóa phải đi từ process request tới process scrape (BE-16, RE-018)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.meeting import Meeting
from app.services.storage.local import LocalStorage
from tests.integration.test_rerun_in_progress_postgres import _meeting_with_transcript

pytestmark = pytest.mark.pg_concurrent

REQUEST = """
import json, os
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.main import create_app
from app.api.deps import get_current_user
from app.db.session import get_engine
from app.db.models.user import User
with Session(get_engine()) as db:
    user = db.get(User, os.environ['TEST_USER_ID'])
    db.expunge(user)
app = create_app()
app.dependency_overrides[get_current_user] = lambda: user
with TestClient(app) as client:
    response = client.patch(os.environ['TEST_EDIT_URL'], json={'text': 'Bản sửa', 'version': 1})
    print(json.dumps({'status': response.status_code, 'error': response.json()['error']['code']}))
"""

SCRAPE = """
import json
from fastapi.testclient import TestClient
from app.main import create_app
with TestClient(create_app()) as client:
    response = client.get('/metrics')
    samples = [float(line.rsplit(' ', 1)[1]) for line in response.text.splitlines()
               if line.startswith('meeting_lock_timeouts_total ')]
    print(json.dumps({'status': response.status_code, 'samples': samples}))
"""


def test_a_real_lock_timeout_reaches_metrics_in_another_process(
    db_session: Session, tmp_path: Path, require_postgres: str
) -> None:
    """Biến môi trường có mặt trước import prometheus_client trong mỗi interpreter mới."""
    storage = LocalStorage(tmp_path / "storage")
    user, meeting, _, segment = _meeting_with_transcript(db_session, storage, "ready", "succeeded")
    meeting_id = meeting.id
    prom_dir = tmp_path / "prometheus"
    prom_dir.mkdir()
    env = {
        **os.environ,
        "DATABASE_URL": require_postgres,
        "PROMETHEUS_MULTIPROC_DIR": str(prom_dir),
        "DB_LOCK_TIMEOUT_MS": "100",
        "PGOPTIONS": "-c statement_timeout=3000",
        "TEST_USER_ID": user.id,
        "TEST_EDIT_URL": f"/api/v1/meetings/{meeting_id}/segments/{segment.id}",
    }

    def run(code):
        result = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=True,
        )
        return json.loads(result.stdout.splitlines()[-1])

    with Session(db_session.get_bind()) as blocker:
        blocker.execute(select(Meeting).where(Meeting.id == meeting_id).with_for_update())
        assert run(REQUEST) == {"status": 503, "error": "SERVICE_UNAVAILABLE"}
    # Ba interpreter đọc độc lập cùng thư mục: counter request của process đã thoát vẫn còn.
    for _ in range(3):
        assert run(SCRAPE) == {"status": 200, "samples": [1.0]}
