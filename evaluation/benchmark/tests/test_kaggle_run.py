import json

import kaggle_run as kg
import pytest
import run_systems as rs

SYSTEMS = {
    "a": {"id": "a", "repeats": 1, "word_timestamps": True},
    "b": {"id": "b", "repeats": 1, "word_timestamps": False},
}


def test_every_system_runs_on_kaggle_exactly_once():
    ran = [system for lane in kg.LANES for system in lane]
    assert sorted(ran) == sorted(rs.load_systems())


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def output(tmp_path, monkeypatch):
    """Output đủ của hai notebook cho hai hệ thống, mỗi bộ một clip."""
    monkeypatch.setattr(rs, "load_systems", lambda: SYSTEMS)
    monkeypatch.setattr(rs.cm, "read_manifest", lambda _path: ([], [{"id": "clip"}]))
    monkeypatch.setattr(rs, "RUNS", tmp_path / "local" / "runs")
    monkeypatch.setattr(rs, "PRIVATE_RUNS", tmp_path / "local" / "private")
    quality, speed = tmp_path / "wer", tmp_path / "speed"
    env = json.dumps({"git": {"sha": "abc", "dirty": False}, "gpu": "Tesla T4"})
    for system, suite, n in rs.jobs(SYSTEMS, rs.SUITES, SYSTEMS):
        folder = "private" if suite in rs.PRIVATE_SUITES else "runs"
        _write(quality / folder / suite / system / f"r{n}.jsonl", '{"id": "clip", "text": "x"}\n')
        _write(quality / "runs" / "meta" / f"{system}.{suite}.r{n}.json", env)
    for system in SYSTEMS:
        _write(speed / "runs" / "speed" / f"{system}.json", env)
    return quality, speed


def test_import_replaces_every_earlier_run(output):
    old = rs.run_file("fleurs", "a", 1)
    _write(old, "đo trên máy khác")
    _write(rs.speed_file("a"), "đo trên máy khác")
    assert kg.import_runs(*output) == 0
    assert "clip" in old.read_text(encoding="utf-8")
    assert "Tesla T4" in rs.speed_file("a").read_text(encoding="utf-8")
    assert rs.run_file("vimd", "b", 1).exists()
    assert not rs.run_file("long", "b", 1).exists()


@pytest.mark.parametrize(
    ("folder", "name", "text"),
    [
        (0, "runs/fleurs/a/r1.jsonl", '{"id": "khác", "text": "x"}\n'),
        (0, "runs/meta/a.fleurs.r1.json", '{"git": {"sha": "xyz", "dirty": false}, "gpu": "x"}'),
        (0, "runs/meta/b.vimd.r1.json", '{"git": {"sha": "abc", "dirty": true}, "gpu": "x"}'),
        (1, "runs/speed/b.json", None),
    ],
)
def test_an_incomplete_or_mixed_output_is_refused(output, folder, name, text):
    """Thiếu clip, thiếu lượt đo, hoặc hai phiên bản code khác nhau thì không chép gì."""
    path = output[folder] / name
    path.unlink() if text is None else path.write_text(text, encoding="utf-8")
    kept = rs.run_file("fleurs", "a", 1)
    _write(kept, "cũ")
    assert kg.import_runs(*output) == 1
    assert kept.read_text(encoding="utf-8") == "cũ"
