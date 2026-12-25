import json
import subprocess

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
    return speed, quality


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
        (1, "runs/fleurs/a/r1.jsonl", '{"id": "khác", "text": "x"}\n'),
        (1, "runs/meta/a.fleurs.r1.json", '{"git": {"sha": "xyz", "dirty": false}, "gpu": "x"}'),
        (1, "runs/meta/b.vimd.r1.json", '{"git": {"sha": "abc", "dirty": true}, "gpu": "x"}'),
        (0, "runs/speed/b.json", None),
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


def test_a_system_can_come_from_a_second_notebook(output, tmp_path):
    """Hệ thống hỏng trong notebook đầu được chạy bù; mỗi notebook vẫn chỉ một phiên bản code."""
    speed, quality = output
    second = tmp_path / "wer-2"
    for path in [p for p in quality.rglob("*") if p.is_file()]:
        if "b" in (path.parent.name, path.name.split(".")[0]):
            text = path.read_text(encoding="utf-8").replace("abc", "def")
            _write(second / path.relative_to(quality), text)
            path.unlink()
    assert kg.import_runs(speed, quality) == 1
    assert kg.import_runs(speed, quality, second) == 0
    assert '"def"' in rs.meta_file("b", "vimd", 1).read_text(encoding="utf-8")


def test_a_notebook_can_run_only_some_systems():
    assert kg.lanes(()) == kg.LANES
    assert kg.lanes(("gipformer", "after")) == (("gipformer",), ("after",))
    # Cùng một làn thì chia ra hai GPU.
    assert kg.lanes(("qwen3-asr-0.6b", "qwen3-asr-1.7b")) == (
        ("qwen3-asr-0.6b",),
        ("qwen3-asr-1.7b",),
    )


def test_each_gpu_is_told_which_systems_to_run(monkeypatch, tmp_path):
    """Tiến trình của từng GPU chạy bản code vừa clone, ở đó `ONLY` để trống."""
    started = []

    class Process:
        def __init__(self, command, **options):
            started.append((command[-2:], options["env"]["CUDA_VISIBLE_DEVICES"]))

        def wait(self):
            return 0

    monkeypatch.setattr(kg, "ONLY", ("qwen3-asr-0.6b", "qwen3-asr-1.7b", "after"))
    monkeypatch.setattr(kg.subprocess, "Popen", Process)
    assert kg.quality(tmp_path) == 0
    assert started == [(["lane", "qwen3-asr-0.6b,after"], "0"), (["lane", "qwen3-asr-1.7b"], "1")]


def test_a_broken_system_does_not_stop_the_next_one(monkeypatch):
    ran = []

    def run(command, **_options):
        ran.append(command[-1])
        return subprocess.CompletedProcess(command, 1 if command[-1] == "a" else 0)

    monkeypatch.setattr(kg.subprocess, "run", run)
    assert kg.lane("a,b") == 1
    assert ran == ["a", "b"]
