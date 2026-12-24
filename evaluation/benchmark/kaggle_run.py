"""Chạy phần đo WER còn lại trên Kaggle (PROTOCOL.md, mục 8). Tốc độ vẫn đo trên máy demo.

File này là script của một notebook Kaggle riêng tư, đẩy lên hai lần:

1. Không GPU: dựng dữ liệu từ nguồn gốc, kiểm đúng sha256 đã commit, ghi `data.tar`.
2. GPU T4 x2, gắn output của lượt 1: mỗi GPU chạy một làn trong `LANES`.

Trên máy, sau khi tải output của lượt 2 về:

    cd evaluation && uv run python benchmark/kaggle_run.py import <thư mục>

Lệnh `import` so các lượt đối chứng với lượt đã chạy trên máy demo. Lệch quá `CONTROL_LIMIT` thì
dừng, không chép gì.
"""

from __future__ import annotations

import csv
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REPO, BRANCH = "https://github.com/TAINGUYENVAN0507/SE2026_Codex.git", "feat/asr-benchmark"
WORK, OUT, INPUT = Path("/tmp/repo"), Path("/kaggle/working"), Path("/kaggle/input")

# Bản ffmpeg khác đổi tần số ra mẫu hơi khác, nên phải dùng đúng bản đã dựng dữ liệu.
FFMPEG = "ffmpeg=4.4.0=hca11adc_0"
MICROMAMBA = "https://micro.mamba.pm/api/micromamba/linux-64/latest"
TOOLS = Path("/tmp/tools")

ALL = ("fleurs", "vimd", "noisy", "long", "ggroup")
LANES = (
    (("before", ("fleurs", "vimd")), ("whisper-medium", ALL), ("whisper-small", ALL)),
    (("phowhisper-large", ALL), ("phowhisper-medium", ALL), ("phowhisper-small", ALL)),
)
# Đã chạy đủ trên máy demo; chạy lại trên Kaggle để biết đổi GPU có đổi kết quả không.
CONTROL = (("before", "fleurs"), ("before", "vimd"), ("phowhisper-large", "fleurs"))
CONTROL_LIMIT = 0.001  # 0.1 điểm WER, chốt trước khi chạy


def within_limit(gap: float) -> bool:
    return abs(gap) <= CONTROL_LIMIT + 1e-12


# ------------------------------------------------------------------ trên Kaggle


def _sh(*command: object, cwd: Path | None = None, **env: str) -> None:
    print("$", *command, flush=True)
    subprocess.run([str(c) for c in command], cwd=cwd, env={**os.environ, **env}, check=True)


def _has_gpu() -> bool:
    try:
        return subprocess.run(["nvidia-smi", "-L"]).returncode == 0
    except OSError:
        return False


def _ffmpeg() -> None:
    TOOLS.mkdir(parents=True, exist_ok=True)
    _sh("curl", "-sSfL", "-o", TOOLS / "micromamba.tar.bz2", MICROMAMBA)
    _sh("tar", "-xjf", TOOLS / "micromamba.tar.bz2", "-C", TOOLS, "bin/micromamba")
    create = [TOOLS / "bin/micromamba", "create", "-y", "-q", "-p", TOOLS / "ffmpeg"]
    channel = ["-c", "conda-forge", "--override-channels"]
    _sh(*create, *channel, FFMPEG, MAMBA_ROOT_PREFIX=str(TOOLS / "root"))
    os.environ["PATH"] = f"{TOOLS / 'ffmpeg' / 'bin'}:{os.environ['PATH']}"


def _setup() -> None:
    _ffmpeg()
    _sh(sys.executable, "-m", "pip", "install", "-q", "uv")
    _sh("git", "clone", "-q", "--depth", "1", "--branch", BRANCH, REPO, WORK)
    _sh("git", "log", "--oneline", "-1", cwd=WORK)
    sync = ["uv", "sync", "-q", "--frozen", "--no-dev", "--python", "3.12"]
    _sh(*sync, "--extra", "asr", cwd=WORK / "pipeline")


def _build() -> None:
    """Dựng năm bộ dữ liệu. Manifest hoặc sha256 khác bản đã commit thì dừng."""
    datasets = WORK / "evaluation" / "datasets"
    fetch = (
        "import sys; sys.path.insert(0, 'benchmark'); import asr_suites as s;"
        "from huggingface_hub import snapshot_download as get;"
        "get(s.VIMD, repo_type='dataset', revision=s.VIMD_REVISION,"
        " allow_patterns='data/test-*.parquet', local_dir=s.RAW / 'vimd_test' / 'source')"
    )
    run = ["uv", "run", "-q", "--frozen", "--python", "3.12", "--group", "bench-data"]
    cwd = WORK / "evaluation"
    _sh(
        *run,
        "python",
        "datasets/download.py",
        "fleurs_vi_test_tsv",
        "fleurs_vi_test_audio",
        cwd=cwd,
    )
    _sh(WORK / "pipeline/.venv/bin/python", "-c", fetch, cwd=cwd)
    _sh(*run, "python", "benchmark/asr_suites.py", *ALL, cwd=cwd)
    _sh("git", "diff", "--exit-code", "--stat", cwd=WORK)

    files = {p for p in (datasets / "raw" / "bench_long").iterdir()}
    for suite in ("fleurs", "vimd", "ggroup", "noisy"):
        with (datasets / f"manifest-bench-{suite}.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(line for line in f if not line.startswith("#")):
                files |= {datasets / row["audio_path"], datasets / row["ref_path"]}
    with tarfile.open(OUT / "data.tar", "w") as tar, (OUT / "sha256.txt").open("w") as sums:
        for path in sorted(files):
            name = path.relative_to(datasets).as_posix()
            tar.add(path, name)
            sums.write(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {name}\n")
    print(f"data.tar: {len(files)} file", flush=True)


def _models() -> None:
    code = (
        "import sys; sys.path.insert(0, '../evaluation/benchmark'); import run_systems as r;"
        "from meeting_pipeline.models import fetch_files;"
        "from meeting_pipeline.engines.whisper import asr_repo;"
        "specs = r.load_systems();"
        "print(fetch_files(asr_repo('large-v3-turbo')));"
        "[print(fetch_files(specs[i]['repo'], specs[i]['revision'], specs[i].get('files', ())))"
        " for i in sys.argv[1:]]"
    )
    names = [system for lane in LANES for system, _ in lane if system != "before"]
    _sh(WORK / "pipeline/.venv/bin/python", "-c", code, *names, cwd=WORK / "pipeline")


def _run_lanes() -> int:
    python, script = WORK / "pipeline/.venv/bin/python", WORK / "evaluation/benchmark/kaggle_run.py"
    lanes = [
        subprocess.Popen(
            [str(python), "-u", str(script), "lane", str(n)],
            cwd=WORK / "pipeline",
            env={**os.environ, "CUDA_VISIBLE_DEVICES": str(n), "HF_HUB_OFFLINE": "1"},
        )
        for n in range(len(LANES))
    ]
    return max(lane.wait() for lane in lanes)


def lane(number: int) -> int:
    """Mỗi hệ thống một process, như khi chạy trên máy demo."""
    codes = [
        subprocess.run([sys.executable, "-u", __file__, "system", system, *suites]).returncode
        for system, suites in LANES[number]
    ]
    return max(codes)


def one_system(system: str, suites: list[str]) -> int:
    import run_systems as rs

    rs.RUNS, rs.PRIVATE_RUNS = OUT / "runs", OUT / "private"
    rs.quality(rs.load_systems()[system], [(system, suite, 1) for suite in suites])
    return 0


def on_kaggle() -> int:
    gpu = _has_gpu()
    _setup()
    if not gpu:
        _build()
        return 0
    data = next(INPUT.rglob("data.tar"))
    with tarfile.open(data) as tar:
        tar.extractall(WORK / "evaluation" / "datasets", filter="data")
    _sh("git", "diff", "--exit-code", "--stat", cwd=WORK)
    _models()
    return _run_lanes()


# ------------------------------------------------------------------ trên máy, sau khi tải về


def copy_runs(source: Path) -> None:
    """Chép output và file môi trường của các hệ thống đã chuyển sang Kaggle."""
    import run_systems as rs

    for name, target in (("runs", rs.RUNS), ("private", rs.PRIVATE_RUNS)):
        for path in sorted((source / name).glob("*/*/r1.jsonl")):
            suite, system = path.parts[-3], path.parts[-2]
            if system == "before":
                continue
            for a, b in (
                (path, target / suite / system / path.name),
                (
                    source / "runs" / "meta" / f"{system}.{suite}.r1.json",
                    rs.meta_file(system, suite, 1),
                ),
            ):
                b.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(a, b)


def import_runs(source: Path) -> int:
    import compare as c
    import run_systems as rs

    bench, ok = c.Benchmark(rs.load_systems()), True
    for system, suite in CONTROL:
        folder = "private" if suite in rs.PRIVATE_SUITES else "runs"
        path = source / folder / suite / system / "r1.jsonl"
        here = c.read_run(rs.run_file(suite, system, 1))
        there = c.read_run(path)
        a = c.totals(bench.score(suite, system, 1))["wer"]
        b = c.totals(c.score_run(bench.rows(suite), c.suites.DATASETS, path))["wer"]
        same = sum(here[i]["text"] == there[i]["text"] for i in here)
        ok &= within_limit(b - a)
        print(
            f"{system} {suite}: máy demo {100 * a:.2f} %, Kaggle {100 * b:.2f} %, "
            f"{same}/{len(here)} clip cho cùng transcript"
        )
    if not ok:
        print("lệch quá giới hạn đối chứng, không chép", file=sys.stderr)
        return 1
    copy_runs(source)
    print("đã chép output của Kaggle")
    return 0


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["lane", number]:
            raise SystemExit(lane(int(number)))
        case ["system", system, *suites]:
            raise SystemExit(one_system(system, suites))
        case ["import", folder]:
            raise SystemExit(import_runs(Path(folder)))
        case _ if OUT.exists():
            raise SystemExit(on_kaggle())
        case _:
            raise SystemExit(__doc__)
