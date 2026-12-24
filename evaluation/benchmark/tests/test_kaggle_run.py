import json

import kaggle_run as kg
import pytest
import run_systems as rs


def test_kaggle_runs_every_suite_of_the_systems_moved_there():
    systems = rs.load_systems()
    moved = {system for lane in kg.LANES for system, _ in lane} - {"before"}
    for lane in kg.LANES:
        for system, suites in lane:
            if system != "before":
                wanted = [s for _, s, _ in rs.jobs(systems, rs.SUITES, [system])]
                assert list(suites) == wanted, system
    assert moved == {
        "whisper-medium",
        "whisper-small",
        "phowhisper-large",
        "phowhisper-medium",
        "phowhisper-small",
    }


def test_control_runs_are_part_of_the_kaggle_jobs():
    planned = {(system, s) for lane in kg.LANES for system, suites in lane for s in suites}
    assert set(kg.CONTROL) <= planned


def _run(root, name, private, suite, system, texts):
    base = root / ("private" if private else "runs")
    out = base / suite / system / "r1.jsonl"
    out.parent.mkdir(parents=True)
    out.write_text("".join(json.dumps({"id": i, "text": t}) + "\n" for i, t in texts.items()))
    meta = root / "runs" / "meta" / f"{system}.{suite}.r1.json"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(name)
    return out


def test_only_systems_without_a_local_product_run_are_copied(tmp_path, monkeypatch):
    remote, local = tmp_path / "kaggle", tmp_path / "local"
    monkeypatch.setattr(rs, "RUNS", local / "runs")
    monkeypatch.setattr(rs, "PRIVATE_RUNS", local / "private")
    _run(remote, "kaggle", False, "fleurs", "before", {"a": "x"})
    _run(remote, "kaggle", False, "fleurs", "whisper-small", {"a": "new"})
    _run(remote, "kaggle", True, "vimd", "whisper-small", {"a": "new"})
    kept = _run(local, "demo", False, "fleurs", "before", {"a": "old"})
    kg.copy_runs(remote)
    assert "old" in kept.read_text()
    assert rs.run_file("fleurs", "whisper-small", 1).exists()
    assert rs.run_file("vimd", "whisper-small", 1).exists()
    assert rs.meta_file("whisper-small", "vimd", 1).read_text() == "kaggle"
    assert rs.meta_file("before", "fleurs", 1).read_text() == "demo"


@pytest.mark.parametrize(
    ("gap", "ok"), [(0.0, True), (0.001, True), (-0.001, True), (0.0011, False)]
)
def test_control_gap_limit_is_a_tenth_of_a_point(gap, ok):
    assert kg.within_limit(gap) is ok
