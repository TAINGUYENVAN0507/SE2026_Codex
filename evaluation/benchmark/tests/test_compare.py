import json

import compare as c
import pytest


@pytest.fixture
def data(tmp_path):
    """Hai câu tham chiếu và hàm ghi output của một hệ thống."""
    refs = {"a": "Xin chào các bạn.", "b": "Hôm nay họp lúc 9 giờ."}
    rows = []
    for clip, text in refs.items():
        (tmp_path / f"{clip}.txt").write_text(text, encoding="utf-8")
        rows.append({"id": clip, "ref_path": f"{clip}.txt", "notes": "region=North;gender=1"})

    def write(name: str, hyps: dict[str, str], error: str | None = None):
        path = tmp_path / f"{name}.jsonl"
        lines = [
            json.dumps(
                {"id": k, "text": v, "error": error, "engine": "e", "audio_sec": 2, "proc_sec": 1}
            )
            for k, v in hyps.items()
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    return tmp_path, rows, write


def test_scores_each_clip_against_its_reference(data):
    base, rows, write = data
    run = c.score_run(rows, base, write("x", {"a": "xin chào bạn", "b": "Hôm nay họp lúc 9h."}))
    assert [(s.id, s.ref, s.errors) for s in run] == [("a", 4, 1), ("b", 6, 0)]
    assert run[0].deletions == 1


def test_a_missing_clip_stops_the_scoring(data):
    base, rows, write = data
    with pytest.raises(c.InputError, match="thiếu 1 clip"):
        c.score_run(rows, base, write("x", {"a": "xin chào"}))


def test_a_failed_clip_counts_as_all_words_lost(data):
    base, rows, write = data
    run = c.score_run(rows, base, write("x", {"a": "", "b": ""}, error="RuntimeError"))
    assert sum(s.errors for s in run) == 10
    assert all(s.failed for s in run)


def test_repeats_are_averaged_per_clip(data):
    base, rows, write = data
    nine = "hôm nay họp lúc 9h"
    good = c.score_run(rows, base, write("r1", {"a": "xin chào các bạn", "b": nine}))
    bad = c.score_run(rows, base, write("r2", {"a": "xin chào", "b": nine}))
    assert c.mean_errors([good, bad]) == {"a": 1.0, "b": 0.0}


def test_noisy_versions_of_a_sentence_share_a_cluster():
    assert c.cluster("fleurs-1-2--far_mic") == c.cluster("fleurs-1-2--reverb_rt60_08")
    assert c.cluster("vimd-59_0001") != c.cluster("vimd-59_0002")


def test_best_wer_needs_both_suites_and_a_clear_gap():
    ranks = {"fleurs": ["x", "y"], "vimd": ["x", "y"]}
    assert c.best_wer(ranks, lambda suite, a, b: True) == "x"
    assert c.best_wer(ranks, lambda suite, a, b: suite == "fleurs") is None
    assert c.best_wer({"fleurs": ["x", "y"], "vimd": ["y", "x"]}, lambda *_: True) is None


def test_reports_hold_no_transcript_text(data):
    base, rows, write = data
    run = c.score_run(rows, base, write("x", {"a": "từ lạ hoắc", "b": "zzz"}))
    lines = c.per_sample_rows("vimd", "x", 1, run)
    assert "hoắc" not in json.dumps(lines, ensure_ascii=False)
    assert "chào" not in json.dumps(lines, ensure_ascii=False)


def test_notes_are_read_as_groups():
    assert c.groups({"notes": "region=South;gender=0", "condition": ""}) == {
        "region": "South",
        "gender": "0",
    }
    assert c.groups({"notes": "raw_transcription của FLEURS", "condition": "far_mic"}) == {
        "condition": "far_mic"
    }
