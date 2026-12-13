import shutil

import pytest
from sqlalchemy import create_engine

from app.db.base import Base
from scripts.profile_post_meetings import compare_probes


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="Cần ffprobe thật")
def test_profile_same_audio(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    rows = compare_probes(engine, tmp_path, repeats=1)
    assert [r["real"] for r in rows] == [False, True]
    assert rows[0]["bytes"] == rows[1]["bytes"] == 96044
    assert all(r[k] > 0 for r in rows for k in ("hash_ms", "storage_ms", "probe_ms", "commit_ms"))
