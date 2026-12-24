import asr_suites as s
import pytest


def rows():
    return [
        {"filename": f"{p}_{i}", "province": p, "speaker": f"{p}-spk{i // 2}"}
        for p in ("BacGiang", "CaMau")
        for i in range(10)
    ]


def test_stratified_takes_the_same_number_from_every_group():
    picked = s.stratified(rows(), "province", 2, seed=1, distinct="speaker")
    assert [r["province"] for r in picked] == ["BacGiang"] * 2 + ["CaMau"] * 2


def test_stratified_never_takes_two_clips_of_one_speaker():
    for seed in range(20):
        picked = s.stratified(rows(), "province", 3, seed=seed, distinct="speaker")
        assert len({r["speaker"] for r in picked}) == 6


def test_stratified_does_not_depend_on_input_order():
    a = s.stratified(rows(), "province", 2, seed=5, distinct="speaker")
    b = s.stratified(rows()[::-1], "province", 2, seed=5, distinct="speaker")
    assert a == b


def test_stratified_fails_when_a_group_is_too_small():
    with pytest.raises(ValueError, match="BacGiang"):
        s.stratified(rows(), "province", 6, seed=1, distinct="speaker")


def test_layout_puts_clips_one_after_another_with_a_gap():
    files = s.layout([("a", 10.0), ("b", 20.0), ("c", 25.0)], max_sec=32.0, gap_sec=1.0)
    assert files == [
        [("a", 0.0, 10.0), ("b", 11.0, 31.0)],
        [("c", 0.0, 25.0)],
    ]


def test_layout_keeps_a_clip_longer_than_the_limit():
    assert s.layout([("a", 50.0)], max_sec=30.0, gap_sec=1.0) == [[("a", 0.0, 50.0)]]


def test_vimd_row_keeps_text_out_of_the_committed_manifest():
    row = s.vimd_row(
        {
            "region": "South",
            "province_name": "CaMau",
            "filename": "69_0001.wav",
            "text": "lời nói thật",
            "speakerID": "spk_69_0001",
            "gender": 0,
        },
        duration=12.5,
    )
    assert row["id"] == "vimd-69_0001"
    assert row["license"] == "CC-BY-NC-ND-4.0"
    assert row["ref_path"].startswith("raw/")
    assert "lời nói thật" not in "".join(row.values())
    assert row["notes"] == "region=South;province=CaMau;gender=0"


def test_fleurs_only_uses_sentences_no_earlier_manifest_has(tmp_path):
    from import_fleurs import Clip

    clips = [Clip(str(n), f"{n}{k}.wav", "x", 16000, "MALE") for n in range(6) for k in "ab"]
    picked = s.unseen_fleurs(clips, used={"0", "3"}, seed=1)
    assert [c.sentence_id for c in picked] == ["1", "2", "4", "5"]


def test_a_file_already_downloaded_is_not_fetched_again(tmp_path, monkeypatch):
    target = tmp_path / "x.parquet"
    target.write_bytes(b"cu")
    monkeypatch.setattr(s.urllib.request, "urlopen", None)  # gọi mạng thì lỗi ngay
    assert s._download("a/b", "0" * 40, "f", target).read_bytes() == b"cu"


def test_an_interrupted_download_leaves_no_finished_file(tmp_path, monkeypatch):
    class Broken:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, _size=-1):
            raise ConnectionError

    monkeypatch.setattr(s.urllib.request, "urlopen", lambda url, timeout: Broken())
    with pytest.raises(ConnectionError):
        s._download("a/b", "0" * 40, "f", tmp_path / "x.parquet")
    assert not (tmp_path / "x.parquet").exists()
