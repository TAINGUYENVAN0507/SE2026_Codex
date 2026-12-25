import csv
import shutil
import wave

import published_data as p
import pytest

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="cần ffmpeg")


def rows() -> list[dict[str, str]]:
    with p.CLIPS.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_the_table_lists_every_clip_of_the_benchmark():
    count: dict[str, int] = {}
    for row in rows():
        count[row["suite"]] = count.get(row["suite"], 0) + 1
    assert count == {"fleurs": 187, "noisy": 90, "vimd": 126, "ggroup": 200}


def test_every_published_clip_is_in_the_repo_and_nothing_else_is():
    listed = {row["file"] for row in rows() if row["file"]}
    found = {f.relative_to(p.DATA).as_posix() for f in p.DATA.rglob("*.flac")}
    assert listed == found


def test_only_cc_by_clips_carry_audio_or_text():
    """ViMD và G-Group không phân phối lại: chỉ có id, thời lượng, sha256."""
    for row in rows():
        published = row["licence"] == "CC-BY-4.0"
        assert bool(row["file"]) == published
        assert bool(row["transcript"]) == published


@needs_ffmpeg
def test_the_audio_has_the_recorded_samples():
    assert p.check() == []


@needs_ffmpeg
def test_unpack_writes_the_wav_the_benchmark_expects(tmp_path):
    row = next(r for r in rows() if r["file"])
    [target] = p.unpack([row], tmp_path)
    with wave.open(str(target)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        assert p.sha256(w.readframes(w.getnframes())) == row["pcm_sha256"]
    # File đã có thì giữ nguyên: đó có thể là bản gốc tải từ FLEURS.
    target.write_bytes(b"ban goc")
    assert p.unpack([row], tmp_path) == []
    assert target.read_bytes() == b"ban goc"
