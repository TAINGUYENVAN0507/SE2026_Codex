"""Dữ liệu của benchmark được đưa lên repo: `data/` (xem `data/README.md`).

    cd evaluation
    uv run python benchmark/published_data.py unpack   # trải audio ra đúng chỗ benchmark đọc
    uv run python benchmark/published_data.py check    # kiểm từng mẫu âm thanh
    uv run python benchmark/published_data.py pack     # dựng lại `data/` từ `datasets/raw/`

Chỉ `fleurs` và `noisy` (CC BY 4.0) có audio và transcript. `vimd` và `ggroup` không được phân
phối lại nên chỉ có id, thời lượng và sha256. sha256 tính trên mẫu 16 kHz, mono, 16-bit: đúng
thứ mọi hệ thống nhận được, không phụ thuộc file là WAV hay FLAC.
"""

from __future__ import annotations

import csv
import hashlib
import subprocess
import sys
import wave
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import asr_suites as suites  # noqa: E402

DATA = HERE / "data"
CLIPS = DATA / "clips.csv"
SUITES = ("fleurs", "noisy", "vimd", "ggroup")
OPEN_LICENCE = "CC-BY-4.0"
COLUMNS = ["suite", "id", "duration_sec", "licence", "condition", "notes"]
COLUMNS += ["file", "pcm_sha256", "transcript"]
WORKERS = 4


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _ffmpeg(source: Path, *output: str) -> bytes:
    command = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source)]
    return subprocess.run([*command, *output], capture_output=True, check=True).stdout


def samples(path: Path) -> bytes:
    """Mẫu âm thanh như stage preprocess của sản phẩm đưa cho model."""
    return _ffmpeg(path, "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "s16le", "-")


def _manifest(suite: str) -> list[dict[str, str]]:
    return suites.cm.read_manifest(suites.manifest(suite))[1]


def _pack_clip(suite: str, row: Mapping[str, str]) -> dict[str, str]:
    source = suites.DATASETS / row["audio_path"]
    pcm, name, transcript = samples(source), "", ""
    if row["license"] == OPEN_LICENCE:
        name = f"{suite}/{row['id']}.flac"
        target = DATA / name
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = ["-ac", "1", "-ar", "16000", "-sample_fmt", "s16", "-compression_level", "12"]
        _ffmpeg(source, *flags, "-bitexact", str(target))
        if samples(target) != pcm:
            raise ValueError(f"{row['id']}: FLAC khác mẫu gốc")
        transcript = (suites.DATASETS / row["ref_path"]).read_text(encoding="utf-8").strip()
    return {
        "suite": suite,
        "id": row["id"],
        "duration_sec": row["duration_sec"],
        "licence": row["license"],
        "condition": row["condition"],
        "notes": row["notes"],
        "file": name,
        "pcm_sha256": sha256(pcm),
        "transcript": transcript,
    }


def pack() -> None:
    work = [(suite, row) for suite in SUITES for row in _manifest(suite)]
    with ThreadPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(lambda item: _pack_clip(*item), work))
    with CLIPS.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def clips() -> list[dict[str, str]]:
    with CLIPS.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check() -> list[str]:
    """Id của các clip có mẫu âm thanh khác giá trị đã ghi."""
    rows = [r for r in clips() if r["file"]]
    with ThreadPoolExecutor(WORKERS) as pool:
        found = list(pool.map(lambda r: sha256(samples(DATA / r["file"])), rows))
    return [r["id"] for r, value in zip(rows, found, strict=True) if value != r["pcm_sha256"]]


def unpack(rows: Iterable[Mapping[str, str]], root: Path = suites.DATASETS) -> list[Path]:
    """Ghi WAV vào đường dẫn trong manifest. File đã có thì giữ nguyên."""
    paths = {r["id"]: r["audio_path"] for suite in ("fleurs", "noisy") for r in _manifest(suite)}
    written = []
    for row in rows:
        target = root / paths[row["id"]] if row["file"] else None
        if target is None or target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(target), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(samples(DATA / row["file"]))
        written.append(target)
    return written


def main(argv: list[str]) -> int:
    match argv:
        case ["pack"]:
            pack()
            print(f"đã ghi {len(clips())} clip vào {DATA.name}/")
        case ["check"]:
            wrong = check()
            print(f"sai: {', '.join(wrong)}" if wrong else "mọi clip đúng từng mẫu")
            return bool(wrong)
        case ["unpack"]:
            print(f"đã trải {len(unpack(clips()))} file WAV vào datasets/raw/")
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
