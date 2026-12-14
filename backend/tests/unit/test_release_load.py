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


def test_resource_gaps_and_restarts(monkeypatch):
    from scripts import compose_samples as samples

    monkeypatch.setattr(samples, "resources", lambda _: {"api": dict(instance="a", restarts=2)})
    row = samples.sample("test", {"api": dict(instance="a", restarts=1)})
    assert row["missing"] == ["db", "worker"]
    assert row["restarted"] == ["api"]


def test_pool_timer():
    from app.db.session import POOL_ACQUIRE, TimedPool

    engine = create_engine("sqlite://", poolclass=TimedPool)

    def count():
        return next(s.value for s in POOL_ACQUIRE.collect()[0].samples if s.name.endswith("_count"))

    before = count()
    with engine.connect():
        assert count() == before + 1
    engine.dispose()


def test_lab_rejects_unsafe_name_and_excess_admission():
    from scripts.release_lab import measure, stack

    with pytest.raises(ValueError):
        measure("test", "../outside")
    with pytest.raises(ValueError), stack(limit=21):
        pytest.fail("Không được khởi động project")


def test_distinct_workload_preserves_wav_length_and_rate(tmp_path):
    import io
    import wave

    from scripts.load_vt018 import client_audio, make_wav
    from scripts.release_lab import measure

    path = tmp_path / "generated.wav"
    make_wav(path)
    original = client_audio(path, 0, False)
    payloads = {client_audio(path, i, True) for i in range(247)}
    assert len(payloads) == 247 and original not in payloads
    for body in payloads:
        assert len(body) == len(original)
        with wave.open(io.BytesIO(body)) as wav:
            assert wav.getframerate() == 16000 and wav.getnframes() == 48000
    for count in (0, 41):
        with pytest.raises(ValueError):
            measure("test", "unused", n=40, client_procs=count)


def test_soak_rejects_resource_gaps_and_container_restarts(monkeypatch):
    from scripts import release_soak as soak

    assert soak.memory_mib("0.5GiB") == 512
    assert soak.memory_mib("512KiB") == 0.5
    assert soak.memory_mib("12MiB") == 12
    with pytest.raises(ValueError):
        soak.memory_mib("--")
    row = {"missing": [], "restarted": [], "services": {"api": {"memory": "1GiB", "restarts": 0}}}
    monkeypatch.setattr(soak.compose_samples, "sample", lambda *_: row)
    assert soak.snapshot("test", {}) == {"api": 1024}
    row["services"]["api"]["restarts"] = 1
    with pytest.raises(RuntimeError):
        soak.snapshot("test", {})
    row["services"]["api"]["restarts"] = 0
    row["missing"] = ["db"]
    with pytest.raises(RuntimeError):
        soak.snapshot("test", {})
