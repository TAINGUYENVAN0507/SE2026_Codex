"""Chạy cả benchmark trên Kaggle (PROTOCOL.md, mục 8).

File này là script của các notebook Kaggle riêng tư, khác nhau ở hằng `MODE`:

1. `build`, không GPU: dựng dữ liệu từ nguồn gốc, kiểm đúng sha256 đã commit, ghi `data.tar`.
2. `quality`, GPU T4 x2, gắn output của notebook 1: mỗi GPU chạy một làn trong `LANES`.
3. `speed`, GPU T4 x2, gắn output của notebook 1: từng hệ thống một, máy không làm việc gì khác.

`ONLY` để chạy bù vài hệ thống. Trên máy, sau khi tải output về:

    cd evaluation && uv run python benchmark/kaggle_run.py import <speed> <quality> [<quality>...]

`import` dừng, không chép gì, nếu thiếu lượt đo nào hoặc một notebook có hai phiên bản code.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from pathlib import Path

MODE = "quality"
ONLY: tuple[str, ...] = ()
REPO, BRANCH = "https://github.com/TAINGUYENVAN0507/SE2026_Codex.git", "feat/asr-benchmark"
WORK, OUT, INPUT = Path("/tmp/repo"), Path("/kaggle/working"), Path("/kaggle/input")

# Bản ffmpeg khác đổi tần số ra mẫu hơi khác, nên phải dùng đúng bản đã dựng dữ liệu.
FFMPEG = "ffmpeg=4.4.0=hca11adc_0"
MICROMAMBA = "https://micro.mamba.pm/api/micromamba/linux-64/latest"
TOOLS = Path("/tmp/tools")

# Bản CUDA: container của Kaggle không có trình điều khiển Vulkan của NVIDIA.
LLAMA_TAG = "b13681"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}"
LLAMA_FILES = {
    f"llama-{LLAMA_TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz": (
        "1ba2852245ae961174b8ba04551446062ed22659da6a158b509431746ff86c0c"
    ),
    f"cudart-llama-{LLAMA_TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz": (
        "2a06ccf7f64d8fd337fe950ca08296bf93de1cea2d5a4e15f3026a88dc94544a"
    ),
}

SUITES = ("fleurs", "vimd", "noisy", "long", "ggroup")
# Hai làn dài gần bằng nhau. Qwen đứng đầu vì chỉ nó cần llama.cpp: hỏng thì biết sớm.
LANES = (
    (
        "qwen3-asr-0.6b",
        "qwen3-asr-1.7b",
        "before",
        "whisper-large-v3",
        "whisper-medium",
        "whisper-small",
        "gipformer",
    ),
    ("after", "phowhisper-large", "phowhisper-medium", "phowhisper-small", "zipformer-30m"),
)


# ------------------------------------------------------------------ trên Kaggle


def lanes(only: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Các làn cần chạy. Chỉ chạy vài hệ thống thì chia đều cho hai GPU."""
    return LANES if not only else (only[::2], only[1::2])


def _sh(*command: object, cwd: Path | None = None, **env: str) -> None:
    print("$", *command, flush=True)
    subprocess.run([str(c) for c in command], cwd=cwd, env={**os.environ, **env}, check=True)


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
    _sh(*run, "python", "benchmark/asr_suites.py", *SUITES, "speed", cwd=cwd)
    _sh("git", "diff", "--exit-code", "--stat", cwd=WORK)

    files = {p for name in ("long", "speed") for p in (datasets / f"raw/bench_{name}").iterdir()}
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
        "print(fetch_files(asr_repo('large-v3-turbo')));"
        "[print(fetch_files(s['repo'], s['revision'], s.get('files', ())))"
        " for s in r.load_systems().values() if 'repo' in s]"
    )
    _sh(WORK / "pipeline/.venv/bin/python", "-c", code, cwd=WORK / "pipeline")


def _llama() -> Path:
    folder = TOOLS / f"llama-{LLAMA_TAG}-cuda"
    folder.mkdir(parents=True)
    for name, digest in LLAMA_FILES.items():
        path = TOOLS / name
        _sh("curl", "-sSfL", "-o", path, f"{LLAMA_URL}/{name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{name}: sai sha256")
        _sh("tar", "-xzf", path, "-C", folder, "--strip-components=1")
    return folder


def _start(command: str, name: str, gpu: int, llama: Path) -> subprocess.Popen:
    script = WORK / "evaluation/benchmark/kaggle_run.py"
    return subprocess.Popen(
        [str(WORK / "pipeline/.venv/bin/python"), "-u", str(script), command, name],
        cwd=WORK / "pipeline",
        env={
            **os.environ,
            "CUDA_DEVICE_ORDER": "PCI_BUS_ID",
            "CUDA_VISIBLE_DEVICES": str(gpu),
            "HF_HUB_OFFLINE": "1",
            "BENCH_LLAMA": str(llama),
            "BENCH_WHOLE_CARD": "1",
        },
    )


def lane(systems: str) -> int:
    """Mỗi hệ thống một process. Một hệ thống hỏng thì các hệ thống sau vẫn chạy."""
    codes = [
        subprocess.run([sys.executable, "-u", __file__, "quality", system]).returncode
        for system in systems.split(",")
    ]
    return max(codes)


def quality(llama: Path) -> int:
    """Mỗi GPU một làn. Tên hệ thống đi theo lệnh: code vừa clone không biết `ONLY` của notebook."""
    running = [
        _start("lane", ",".join(names), gpu, llama)
        for gpu, names in enumerate(lanes(ONLY))
        if names
    ]
    return max(p.wait() for p in running)


def one_system(command: str, system: str) -> int:
    import run_systems as rs

    rs.RUNS, rs.PRIVATE_RUNS = OUT / "runs", OUT / "private"
    systems = rs.load_systems()
    if command == "speed":
        rs.speed(systems[system])
    else:
        rs.quality(systems[system], rs.jobs(systems, SUITES, [system]))
    return 0


def on_kaggle() -> int:
    if MODE != "build":
        _sh("nvidia-smi", "-L")
    _setup()
    if MODE == "build":
        _build()
        return 0
    data = next(INPUT.rglob("data.tar"))
    with tarfile.open(data) as tar:
        tar.extractall(WORK / "evaluation" / "datasets", filter="data")
    _sh("git", "diff", "--exit-code", "--stat", cwd=WORK)
    _models()
    llama = _llama()
    if MODE == "quality":
        return quality(llama)
    return max(_start("speed", s, 0, llama).wait() for names in lanes(ONLY) for s in names)


# ------------------------------------------------------------------ trên máy, sau khi tải về


def _planned(speed: Path, qualities: Sequence[Path]) -> tuple[list[tuple[Path, Path]], list[str]]:
    """Các cặp (file của Kaggle, chỗ đặt trên máy) và những gì còn thiếu hoặc sai."""
    import run_systems as rs

    systems, pairs, wrong = rs.load_systems(), [], []
    versions: dict[Path, set[str]] = {source: set() for source in (speed, *qualities)}

    def environment(source: Path, path: Path, target: Path) -> None:
        if not path.exists():
            wrong.append(f"thiếu {path.name}")
            return
        env = json.loads(path.read_text(encoding="utf-8"))
        versions[source].add(env["git"]["sha"])
        if env["git"]["dirty"]:
            wrong.append(f"{path.name}: code đã bị sửa")
        pairs.append((path, target))

    for system, suite, repeat in rs.jobs(systems, SUITES, list(systems)):
        folder = "private" if suite in rs.PRIVATE_SUITES else "runs"
        has = [q for q in qualities if any((q / "runs" / "meta").glob(f"{system}.*"))]
        quality = has[0] if has else qualities[0]
        path = quality / folder / suite / system / f"r{repeat}.jsonl"
        _, rows = rs.cm.read_manifest(rs.suites.manifest("vimd" if suite == "long" else suite))
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        if sorted(json.loads(line)["id"] for line in lines) != sorted(r["id"] for r in rows):
            wrong.append(f"{system} {suite} r{repeat}: không đủ clip")
        pairs.append((path, rs.run_file(suite, system, repeat)))
        meta = rs.meta_file(system, suite, repeat)
        environment(quality, quality / "runs" / "meta" / meta.name, meta)
    for system in systems:
        target = rs.speed_file(system)
        environment(speed, speed / "runs" / "speed" / target.name, target)
    wrong += [f"{s.name}: nhiều phiên bản code" for s, found in versions.items() if len(found) > 1]
    return pairs, wrong


def import_runs(speed: Path, *qualities: Path) -> int:
    pairs, wrong = _planned(speed, qualities)
    if wrong:
        print("không chép gì:", *wrong, sep="\n- ", file=sys.stderr)
        return 1
    for source, target in pairs:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    print(f"đã chép {len(pairs)} file")
    return 0


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["lane", systems]:
            raise SystemExit(lane(systems))
        case [("quality" | "speed") as command, system]:
            raise SystemExit(one_system(command, system))
        case ["import", speed, *qualities] if qualities:
            raise SystemExit(import_runs(Path(speed), *map(Path, qualities)))
        case _ if OUT.exists():
            raise SystemExit(on_kaggle())
        case _:
            raise SystemExit(__doc__)
