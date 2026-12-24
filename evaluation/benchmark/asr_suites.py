"""Dựng dữ liệu của benchmark ASR: chọn clip có seed, tải, ghi manifest (PROTOCOL.md, mục 2).

    uv run --group bench-data python benchmark/asr_suites.py fleurs vimd ggroup noisy long speed

Audio và transcript của ViMD, G-Group nằm trong `datasets/raw/` (không commit: giấy phép không
cho phân phối lại). Manifest commit chỉ có id, thời lượng và nhóm; `checksums.csv` giữ sha256
của audio và transcript để lần dựng sau biết có đúng dữ liệu cũ hay không.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL_ROOT = HERE.parent
for _sub in ("datasets", "noisy_audio"):
    if str(EVAL_ROOT / _sub) not in sys.path:
        sys.path.insert(0, str(EVAL_ROOT / _sub))

import check_manifest as cm  # noqa: E402
import import_fleurs as fleurs  # noqa: E402

DATASETS = EVAL_ROOT / "datasets"
RAW = DATASETS / "raw"
CHECKSUMS = HERE / "checksums.csv"
SEED = 20261224

VIMD = "nguyendv02/ViMD_Dataset"
VIMD_REVISION = "3a5b30157034e7eadd5c75fae1a820c6f9383398"
VIMD_FILES, VIMD_PER_PROVINCE = 14, 2
VIMD_HOWTO = (
    f"Tải (6.2 GB): hf download {VIMD} --repo-type dataset --revision {VIMD_REVISION} "
    "--include 'data/test-*.parquet' --local-dir evaluation/datasets/raw/vimd_test/source"
)
GGROUP = {
    "edu": "9a15ad66d229187c9acc1a5c5ea9811c2e27ddf7",
    "tech": "0b8c87452173239063fe389662c2f034307bedb6",
    "finance": "ebadeb02804de29423668802f797e5f563143da5",
    "pubadmin": "40aabb05703f30cda255890aaf11f15be21a970f",
}
GGROUP_PER_DOMAIN = 50

NOISY_CLIPS = 30
NOISY_CONDITIONS = ("far_mic", "babble4_snr10", "reverb_rt60_0.8")
LONG_MAX_SEC, LONG_GAP_SEC = 600.0, 1.0
SPEED_SEC = 180.0


def manifest(suite: str) -> Path:
    return DATASETS / f"manifest-bench-{suite}.csv"


# ------------------------------------------------------------------ chọn mẫu


def stratified(
    rows: Iterable[dict], group: str, per_group: int, seed: int, distinct: str | None = None
) -> list[dict]:
    """`per_group` dòng cho mỗi nhóm; `distinct`: không lấy hai dòng cùng giá trị (người nói)."""
    groups: dict[str, list[dict]] = {}
    for row in sorted(rows, key=lambda r: r["filename"]):
        groups.setdefault(row[group], []).append(row)
    rng = random.Random(seed)
    picked = []
    for name in sorted(groups):
        members = groups[name]
        rng.shuffle(members)
        chosen: list[dict] = []
        for row in members:
            if distinct and row[distinct] in {c[distinct] for c in chosen}:
                continue
            chosen.append(row)
            if len(chosen) == per_group:
                break
        if len(chosen) < per_group:
            raise ValueError(f"nhóm {name} chỉ có {len(chosen)}/{per_group} dòng dùng được")
        picked += sorted(chosen, key=lambda r: r["filename"])
    return picked


def unseen_fleurs(clips: list[fleurs.Clip], used: set[str], seed: int) -> list[fleurs.Clip]:
    """Một clip cho mỗi câu FLEURS chưa có trong manifest nào trước đây."""
    fresh = [c for c in clips if c.sentence_id not in used]
    return fleurs.select(fresh, len(fresh), seed)


def layout(
    clips: Sequence[tuple[str, float]], max_sec: float, gap_sec: float
) -> list[list[tuple[str, float, float]]]:
    """Xếp clip nối nhau thành các file dài tối đa `max_sec`: `(id, bắt đầu, kết thúc)`."""
    files: list[list[tuple[str, float, float]]] = []
    for clip, seconds in clips:
        start = files[-1][-1][2] + gap_sec if files else 0.0
        if not files or start + seconds > max_sec:
            files.append([])
            start = 0.0
        files[-1].append((clip, start, start + seconds))
    return files


# ------------------------------------------------------------------ dòng manifest


def _row(**values: str) -> dict[str, str]:
    row = dict.fromkeys(cm.COLUMNS, "")
    row.update(split="test", language="vi", purpose="wer", num_speakers="1", **values)
    return row


def vimd_row(item: dict, duration: float) -> dict[str, str]:
    stem = Path(item["filename"]).stem
    return _row(
        id=f"vimd-{stem}",
        source="vimd",
        kind="spontaneous",
        audio_path=f"raw/vimd_test/audio/{stem}.wav",
        ref_path=f"raw/vimd_test/refs/{stem}.txt",
        duration_sec=f"{duration:.3f}",
        license="CC-BY-NC-ND-4.0",
        ref_reviewed_by="ViMD",
        notes=f"region={item['region']};province={item['province_name']};gender={item['gender']}",
    )


def ggroup_row(domain: str, item: dict, duration: float) -> dict[str, str]:
    stem = f"{domain}-{item['id']}"
    return _row(
        id=f"ggroup-{stem}",
        source="ggroup",
        kind="spontaneous",
        audio_path=f"raw/ggroup_test/audio/{stem}.wav",
        ref_path=f"raw/ggroup_test/refs/{stem}.txt",
        duration_sec=f"{duration:.3f}",
        license="CC-BY-NC-4.0",
        ref_reviewed_by="G-Group AI Lab",
        notes=f"domain={domain}",
    )


def write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    errors = cm.check_rows(rows)
    if errors:
        raise ValueError("\n".join(errors))
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cm.COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    minutes = sum(float(r["duration_sec"]) for r in rows) / 60
    print(f"{path.name}: {len(rows)} clip, {minutes:.1f} phút")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin_checksums(rows: list[dict[str, str]]) -> None:
    """Ghi sha256 lần đầu; lần sau khác giá trị đã ghi thì dừng, vì dữ liệu nguồn đã đổi."""
    known: dict[str, dict] = {}
    if CHECKSUMS.exists():
        with CHECKSUMS.open(encoding="utf-8", newline="") as f:
            known = {r["id"]: r for r in csv.DictReader(f)}
    for row in rows:
        item = {
            "id": row["id"],
            "audio_sha256": _sha256(DATASETS / row["audio_path"]),
            "ref_sha256": _sha256(DATASETS / row["ref_path"]),
        }
        if known.setdefault(row["id"], item) != item:
            raise ValueError(f"{row['id']}: audio hoặc transcript khác lần dựng trước")
    with CHECKSUMS.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, ["id", "audio_sha256", "ref_sha256"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(known[k] for k in sorted(known))


# ------------------------------------------------------------------ tải


def _download(dataset: str, revision: str, name: str, target: Path) -> Path:
    """Tải một file của dataset đúng phiên bản ghim, bỏ qua nếu đã có."""
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(".part")
        url = f"https://huggingface.co/datasets/{dataset}/resolve/{revision}/{name}"
        with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as f:
            shutil.copyfileobj(response, f)
        part.rename(target)
    return target


def _convert(source: Path, target: Path) -> float:
    """WAV 16 kHz mono s16 như đầu ra của stage preprocess. Trả về thời lượng (giây)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source)]
        + ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-bitexact", str(target)],
        check=True,
    )
    return (target.stat().st_size - 44) / 32000


def _save(text: str, content: bytes, folder: Path, stem: str) -> float:
    """Ghi transcript và audio đã chuyển về 16 kHz mono. Trả về thời lượng (giây)."""
    audio, ref = folder / "audio" / f"{stem}.wav", folder / "refs" / f"{stem}.txt"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(text.strip() + "\n", encoding="utf-8")
    if not audio.exists():
        download = folder / "download" / stem
        download.parent.mkdir(parents=True, exist_ok=True)
        download.write_bytes(content)
        _convert(download, audio)
        download.unlink()
    return (audio.stat().st_size - 44) / 32000


# ------------------------------------------------------------------ các bộ


def build_fleurs() -> None:
    """Câu FLEURS chưa từng được chấm: không nằm trong tập chỉnh luật và tập kiểm 23/12."""
    used = set()
    for name in ("manifest.csv", "manifest-fleurs-heldout.csv"):
        _, rows = cm.read_manifest(DATASETS / name)
        used |= {r["id"].split("-")[1] for r in rows if r["source"] == "fleurs"}
    clips = unseen_fleurs(fleurs.read_tsv(fleurs.TSV), used, SEED)
    fleurs.import_clips(clips, DATASETS, manifest("fleurs").name)
    write_manifest(manifest("fleurs"), [fleurs.manifest_row(c) for c in clips])


def _vimd_files() -> list[Path]:
    files = sorted((RAW / "vimd_test" / "source" / "data").glob("test-*.parquet"))
    if len(files) != VIMD_FILES:
        raise SystemExit(f"cần {VIMD_FILES} file parquet của ViMD, có {len(files)}. {VIMD_HOWTO}")
    return files


def build_vimd() -> None:
    """Phỏng vấn trên truyền hình: 2 người nói khác nhau cho mỗi tỉnh, 63 tỉnh."""
    import pyarrow.parquet as pq

    folder, files = RAW / "vimd_test", _vimd_files()
    columns = ["region", "province_name", "filename", "text", "speakerID", "gender"]
    rows = [{**r, "file": f} for f in files for r in pq.read_table(f, columns=columns).to_pylist()]
    picked = {
        r["filename"]: r
        for r in stratified(rows, "province_name", VIMD_PER_PROVINCE, SEED, distinct="speakerID")
    }
    built = []
    for file in files:
        source = pq.ParquetFile(file)
        for group in range(source.num_row_groups):
            names = source.read_row_group(group, columns=["filename"])["filename"].to_pylist()
            wanted = [n for n, name in enumerate(names) if name in picked]
            if not wanted:
                continue
            audio = source.read_row_group(group, columns=["audio"])["audio"]
            for n in wanted:
                item, stem = picked[names[n]], Path(names[n]).stem
                seconds = _save(item["text"], audio[n].as_py()["bytes"], folder, stem)
                built.append(vimd_row(item, seconds))
    built.sort(key=lambda r: r["id"])
    pin_checksums(built)
    write_manifest(manifest("vimd"), built)


def build_ggroup() -> None:
    """Bốn bộ test của nhóm làm ra Gipformer: chỉ dùng tham khảo, không dùng để kết luận."""
    import pyarrow.parquet as pq

    folder = RAW / "ggroup_test"
    built = []
    for domain, revision in GGROUP.items():
        file = _download(
            f"g-group-ai-lab/vi-asr-{domain}-test",
            revision,
            "data/test-00000-of-00001.parquet",
            folder / "source" / f"{domain}.parquet",
        )
        rows = [
            {**r, "filename": r["id"], "domain": domain} for r in pq.read_table(file).to_pylist()
        ]
        for item in stratified(rows, "domain", GGROUP_PER_DOMAIN, SEED):
            stem = f"{domain}-{item['id']}"
            seconds = _save(item["text"], item["audio"]["bytes"], folder, stem)
            built.append(ggroup_row(domain, item, seconds))
    built.sort(key=lambda r: r["id"])
    pin_checksums(built)
    write_manifest(manifest("ggroup"), built)


def build_noisy() -> None:
    """Micro đặt xa, nhiều người nói chen, phòng vang: 30 câu của bộ fleurs, 3 điều kiện."""
    import make_noisy as noise

    _, rows = cm.read_manifest(manifest("fleurs"))
    picked = sorted(random.Random(SEED).sample(rows, NOISY_CLIPS), key=lambda r: r["id"])
    seed, conditions = noise.load_conditions()
    wanted = [c for c in conditions if c.id in NOISY_CONDITIONS]
    # Giọng chen lấy từ các câu không được chọn.
    chosen = {r["id"] for r in picked}
    others = [r for r in rows if r["id"] not in chosen][:8]
    babble = [noise.read_audio(DATASETS / r["audio_path"]) for r in others]
    built = []
    for row in picked:
        clip = DATASETS / row["audio_path"]
        paths = noise.make_noisy(clip, RAW / "bench_noisy", wanted, seed, babble)
        for condition, path in paths.items():
            built.append(
                {
                    **row,
                    "id": f"{row['id']}--{condition.replace('.', '')}",
                    "kind": "noisy_synthetic",
                    "condition": condition,
                    "audio_path": path.relative_to(DATASETS).as_posix(),
                }
            )
    write_manifest(manifest("noisy"), sorted(built, key=lambda r: r["id"]))


def _concat(clips: Sequence[Path], gap_sec: float, target: Path) -> None:
    import make_noisy as noise
    import numpy as np

    gap = np.zeros(int(gap_sec * noise.SAMPLE_RATE))
    parts = [part for clip in clips for part in (noise.read_audio(clip), gap)][:-1]
    target.parent.mkdir(parents=True, exist_ok=True)
    noise.write_wav(target, np.concatenate(parts))


def build_long() -> None:
    """Bộ vimd nối thành các file gần 10 phút, nhiều người nói, như file cuộc họp thật."""
    _, rows = cm.read_manifest(manifest("vimd"))
    random.Random(SEED).shuffle(rows)
    by_id = {r["id"]: r for r in rows}
    files = layout([(r["id"], float(r["duration_sec"])) for r in rows], LONG_MAX_SEC, LONG_GAP_SEC)
    folder = RAW / "bench_long"
    for n, spans in enumerate(files):
        clips = [DATASETS / by_id[clip]["audio_path"] for clip, _, _ in spans]
        _concat(clips, LONG_GAP_SEC, folder / f"long-{n}.wav")
    names = {f"long-{n}": spans for n, spans in enumerate(files)}
    (folder / "layout.json").write_text(json.dumps(names, indent=1) + "\n", encoding="utf-8")
    print(f"long: {len(files)} file")


def build_speed() -> None:
    """Một file 3 phút, ghép từ bộ fleurs, chỉ để đo tốc độ và bộ nhớ."""
    _, rows = cm.read_manifest(manifest("fleurs"))
    clips, total = [], 0.0
    for row in rows:
        clips.append(DATASETS / row["audio_path"])
        total += float(row["duration_sec"]) + 0.5
        if total >= SPEED_SEC:
            break
    _concat(clips, 0.5, RAW / "bench_speed" / "speed.wav")
    print(f"speed: {len(clips)} clip, {total:.0f} giây")


BUILDERS = {
    "fleurs": build_fleurs,
    "vimd": build_vimd,
    "ggroup": build_ggroup,
    "noisy": build_noisy,
    "long": build_long,
    "speed": build_speed,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("suites", nargs="+", choices=list(BUILDERS))
    for suite in parser.parse_args(argv).suites:
        BUILDERS[suite]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
