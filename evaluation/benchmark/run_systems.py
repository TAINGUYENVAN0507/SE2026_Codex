"""Chạy các hệ thống trong `systems.yaml` trên các bộ của benchmark (PROTOCOL.md).

Chạy bằng môi trường của `pipeline/`, vì dùng đúng engine của sản phẩm:

    cd pipeline
    uv run python ../evaluation/benchmark/run_systems.py quality --systems before after \\
      --suites fleurs vimd ggroup noisy long
    uv run python ../evaluation/benchmark/run_systems.py speed

- `quality` ghi từng clip vào `runs/<bộ>/<hệ thống>/r<lượt>.jsonl`. Bị ngắt thì chạy lại cùng
  lệnh: các clip đã xong được giữ nguyên.
- `speed` đo RTF, RAM, VRAM trên một file 3 phút. Chạy riêng, không chạy cùng việc khác.
  `BENCH_WHOLE_CARD=1`: VRAM là mức tăng của cả card, dùng trong container (không thấy process).
- Mỗi hệ thống nằm trong một process riêng, nên bộ nhớ của hệ thống này không lẫn vào hệ thống kia.
- Text của các bộ vimd, ggroup, long ghi vào `datasets/raw/` (không commit).
"""

from __future__ import annotations

import argparse
import atexit
import base64
import io
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
EVAL_ROOT = HERE.parent
REPO_ROOT = EVAL_ROOT.parent
for _sub in ("benchmark", "datasets", "performance"):
    if str(EVAL_ROOT / _sub) not in sys.path:
        sys.path.insert(0, str(EVAL_ROOT / _sub))

import asr_suites as suites  # noqa: E402
import check_manifest as cm  # noqa: E402
from bench import parse_nvidia_apps, system_pressure  # noqa: E402

SYSTEMS_FILE = HERE / "systems.yaml"
RUNS = HERE / "runs"
PRIVATE_RUNS = suites.RAW / "bench_runs"
SUITES = ("fleurs", "vimd", "noisy", "long", "ggroup")
PRIVATE_SUITES = ("vimd", "ggroup", "long")
# Hai bộ chính chạy lặp lại, vì Whisper không cho kết quả y hệt giữa các lượt.
REPEATED_SUITES = ("fleurs", "vimd")
PACKAGES = ("faster-whisper", "ctranslate2", "sherpa-onnx", "onnxruntime")
LLAMA = Path(os.environ.get("BENCH_LLAMA") or suites.RAW / "bench_tools" / "llama-b13681-vulkan")
WHOLE_CARD = os.environ.get("BENCH_WHOLE_CARD") == "1"
LOAD_TIMEOUT_SEC = 300
SPEED_RUNS = 3
SAMPLE_SEC = 0.2

Words = list[tuple[str, float, float]]


def load_systems(path: Path = SYSTEMS_FILE) -> dict[str, dict]:
    systems = {}
    for spec in yaml.safe_load(path.read_text(encoding="utf-8"))["systems"]:
        spec.setdefault("repeats", 1)
        if "repo" in spec:
            spec.setdefault("source_url", f"https://huggingface.co/{spec['repo']}")
        systems[spec["id"]] = spec
    return systems


def jobs(systems: dict, suite_names: Sequence[str], ids: Sequence[str]) -> list[tuple]:
    """(hệ thống, bộ, lượt). Bộ long cần mốc thời gian từng từ để chia lời về từng clip."""
    result = []
    for system in ids:
        spec = systems[system]
        for suite in suite_names:
            if suite == "long" and not spec.get("word_timestamps"):
                continue
            repeats = spec["repeats"] if suite in REPEATED_SUITES else 1
            result += [(system, suite, n) for n in range(1, repeats + 1)]
    return result


def run_file(suite: str, system: str, repeat: int) -> Path:
    root = PRIVATE_RUNS if suite in PRIVATE_SUITES else RUNS
    return root / suite / system / f"r{repeat}.jsonl"


def meta_file(system: str, suite: str, repeat: int) -> Path:
    return RUNS / "meta" / f"{system}.{suite}.r{repeat}.json"


def speed_file(system: str) -> Path:
    return RUNS / "speed" / f"{system}.json"


def pending(rows: list[dict], out: Path) -> list[dict]:
    """Các dòng chưa có kết quả. Dòng JSON bị cắt giữa chừng thì xóa để chạy lại."""
    if not out.exists():
        return rows
    done, lines = set(), []
    for line in out.read_text(encoding="utf-8").splitlines():
        try:
            done.add(json.loads(line)["id"])
        except ValueError:
            continue
        lines.append(line + "\n")
    out.write_text("".join(lines), encoding="utf-8")
    return [r for r in rows if r["id"] not in done]


def unfinished(planned: list[tuple]) -> list[tuple]:
    """Các lượt còn việc. Lượt đã xong giữ nguyên file môi trường của lần chạy ra nó."""
    left = []
    for system, suite, repeat in planned:
        _, rows = cm.read_manifest(suites.manifest("vimd" if suite == "long" else suite))
        clips_left = pending(rows, run_file(suite, system, repeat))
        if clips_left or not meta_file(system, suite, repeat).exists():
            left.append((system, suite, repeat))
    return left


# ------------------------------------------------------------------ engine

# Engine nhận WavAudio, trả về (text, các từ kèm mốc thời gian hoặc None, tên engine đã chạy).
Transcribe = Callable[[object], tuple[str, Words | None, str]]


def _model_folder(spec: dict) -> Path:
    from meeting_pipeline.models import fetch_files

    return fetch_files(spec["repo"], spec["revision"], spec.get("files", ()), local_only=True)


def _spread(text: str, start: float, end: float) -> Words:
    """Đoạn không có mốc từng từ: chia đều các từ trong khoảng thời gian của đoạn."""
    tokens = text.split()
    step = (end - start) / len(tokens) if tokens else 0.0
    return [(t, start + n * step, start + (n + 1) * step) for n, t in enumerate(tokens)]


def _segment_engine(engine) -> Transcribe:
    """Engine kiểu Whisper, qua đúng hậu xử lý của stage asr."""
    from meeting_pipeline.stages.asr_post import filter_hallucinations, normalize_segments

    engine.warm_up()

    def run(audio) -> tuple[str, Words, str]:
        raw = engine.transcribe(audio, lambda _value: None)
        kept, _ = filter_hallucinations(normalize_segments(raw, audio.duration_sec))
        words: Words = []
        for seg in kept:
            timed = [(w.w, w.s, w.e) for w in seg.words]
            words += timed or _spread(seg.text, seg.start_sec, seg.end_sec)
        return " ".join(s.text for s in kept), words, engine.name

    return run


def product(spec: dict) -> Transcribe:
    os.environ.pop("INFERENCE_URL", None)
    os.environ.update(spec["env"])
    from meeting_pipeline import engines

    return _segment_engine(engines.asr_engine())


def whisper(spec: dict) -> Transcribe:
    from meeting_pipeline.engines.whisper import FasterWhisperAsr, WhisperConfig

    engine = FasterWhisperAsr(WhisperConfig(model=str(_model_folder(spec))))
    engine.name = f"faster-whisper:{spec['repo']}:{engine.config.compute_type}"
    return _segment_engine(engine)


def whisper_chunks(spec: dict) -> Transcribe:
    """Model dạng Whisper được huấn luyện không có token thời gian (PhoWhisper).

    Chạy theo cách của sản phẩm thì sai lệch cho model này: khi lấy mốc từng từ, faster-whisper
    giải mã lại phần im lặng sau từ cuối, và PhoWhisper bịa thêm câu ở đó. Vì vậy mỗi đoạn VAD
    (tối đa 20 giây) chỉ giải mã một lần, giống cách dùng gốc của model.
    """
    from meeting_pipeline.engines.base import load_float32
    from meeting_pipeline.engines.gipformer import MAX_CHUNK_SEC, MIN_CHUNK_SEC, group_regions
    from meeting_pipeline.engines.whisper import SileroVad, WhisperConfig, load_whisper_model

    config = WhisperConfig(model=str(_model_folder(spec)))
    model = load_whisper_model(config.model, config.device, config.compute_type)
    vad = SileroVad(max_speech_duration_s=MAX_CHUNK_SEC)

    def run(audio) -> tuple[str, Words, str]:
        samples, rate = load_float32(audio), audio.sample_rate
        texts, words = [], []
        for start, end in group_regions(vad.speech_regions(audio)):
            if end - start < MIN_CHUNK_SEC:
                continue
            segments, _ = model.transcribe(
                samples[int(start * rate) : int(end * rate)],
                language=config.language,
                beam_size=config.beam_size,
                condition_on_previous_text=False,
                without_timestamps=True,
                word_timestamps=True,
            )
            # Không có token thời gian thì cả đoạn là một segment; các segment sau là phần im lặng.
            first = next(iter(segments), None)
            if first is not None:
                texts.append(first.text.strip())
                words += [(w.word, start + w.start, start + w.end) for w in first.words or ()]
        return " ".join(texts), words, spec["repo"]

    return run


def transducer(spec: dict) -> Transcribe:
    import sherpa_onnx
    from meeting_pipeline.engines.gipformer import GipformerConfig, GipformerWords

    folder = _model_folder(spec)
    encoder, decoder, joiner, tokens = (str(folder / name) for name in spec["files"])
    config = GipformerConfig(threads=spec.get("threads", GipformerConfig.threads))
    recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=encoder,
        decoder=decoder,
        joiner=joiner,
        tokens=tokens,
        num_threads=config.threads,
        decoding_method="modified_beam_search",
        max_active_paths=4,
    )
    engine = GipformerWords(config, recognizer_factory=lambda _config: recognizer)

    def run(audio) -> tuple[str, Words, str]:
        heard = engine.words(audio, threading.Event())
        return " ".join(w.w.strip() for w in heard), [(w.w, w.s, w.e) for w in heard], spec["repo"]

    return run


def llama(spec: dict) -> Transcribe:
    """Model GGUF chạy bằng llama-server của llama.cpp, nằm trọn trên GPU."""
    from meeting_pipeline.engines.gipformer import MAX_CHUNK_SEC, MIN_CHUNK_SEC, group_regions
    from meeting_pipeline.engines.whisper import SileroVad

    folder = _model_folder(spec)
    model, projector = (str(folder / name) for name in spec["files"])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    binary, env = str(LLAMA / "llama-server"), llama_env()
    listing = subprocess.run([binary, "--list-devices"], env=env, capture_output=True, text=True)
    server = subprocess.Popen(
        [binary, "--model", model, "--mmproj", projector]
        + ["--device", nvidia_device(listing.stdout + listing.stderr)]
        + ["--host", "127.0.0.1", "--port", str(port), "--n-gpu-layers", "99"]
        + ["--ctx-size", "2048", "--parallel", "1"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    atexit.register(server.terminate)
    base = f"http://127.0.0.1:{port}"
    _wait_until_ready(server, f"{base}/health")
    vad = SileroVad(max_speech_duration_s=MAX_CHUNK_SEC)

    def ask(wav: bytes) -> str:
        audio = {"data": base64.b64encode(wav).decode(), "format": "wav"}
        body = {
            "messages": [
                {"role": "user", "content": [{"type": "input_audio", "input_audio": audio}]}
            ],
            "temperature": 0,
            "max_tokens": 512,
        }
        request = urllib.request.Request(
            f"{base}/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            message = json.load(response)["choices"][0]["message"]
        return transcript_only(message["content"] or "")

    def run(audio) -> tuple[str, None, str]:
        rate, parts = audio.sample_rate, []
        with wave.open(str(audio.path), "rb") as w:
            samples = w.readframes(w.getnframes())
        for start, end in group_regions(vad.speech_regions(audio)):
            if end - start < MIN_CHUNK_SEC:
                continue
            parts.append(
                ask(_wav_bytes(samples[int(start * rate) * 2 : int(end * rate) * 2], rate))
            )
        return " ".join(p for p in parts if p), None, spec["repo"]

    return run


def llama_env() -> dict[str, str]:
    paths = [str(LLAMA), os.environ.get("LD_LIBRARY_PATH", "")]
    return {**os.environ, "LD_LIBRARY_PATH": ":".join(p for p in paths if p)}


def nvidia_device(listing: str) -> str:
    """Tên thiết bị của card NVIDIA trong `llama-server --list-devices`."""
    for line in listing.splitlines():
        name, colon, card = line.partition(":")
        if colon and ("NVIDIA" in card or name.strip().startswith("CUDA")):
            return name.strip()
    raise RuntimeError("llama.cpp không thấy card NVIDIA")


def _wait_until_ready(server: subprocess.Popen, url: str) -> None:
    deadline = time.monotonic() + LOAD_TIMEOUT_SEC
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"llama-server dừng với mã {server.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=5):
                return
        except OSError:
            time.sleep(1)
    raise TimeoutError("llama-server không sẵn sàng")


def _wav_bytes(pcm: bytes, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buffer.getvalue()


def transcript_only(content: str) -> str:
    """Bỏ phần nhận diện ngôn ngữ ("language Vietnamese<asr_text>") nếu server trả kèm."""
    return content.rsplit("<asr_text>", 1)[-1].strip()


ENGINES = {
    "product": product,
    "whisper": whisper,
    "whisper_chunks": whisper_chunks,
    "transducer": transducer,
    "llama": llama,
}


# ------------------------------------------------------------------ chạy


def _git() -> dict[str, object]:
    def git(*args: str) -> str:
        command = ["git", *args]
        return subprocess.run(
            command, cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    dirty = git("status", "--porcelain", "--untracked-files=no")
    return {"sha": git("rev-parse", "HEAD"), "dirty": bool(dirty)}


def _gpu() -> str | None:
    query = ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"]
    try:
        return subprocess.run(query, capture_output=True, text=True).stdout.strip() or None
    except OSError:
        return None


def _cpu() -> str | None:
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            return f"{line.partition(':')[2].strip()}, {os.cpu_count()} luồng"
    return None


def environment(spec: dict) -> dict[str, object]:
    return {
        "started_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git": _git(),
        "system": spec,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "gpu": _gpu(),
        "cpu": _cpu(),
        "llama": LLAMA.name if spec["engine"] == "llama" else None,
        "packages": {name: metadata.version(name) for name in PACKAGES},
        "pressure": system_pressure(),
    }


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _append(out: Path, line: dict) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def _timed(transcribe: Transcribe, path: Path) -> dict:
    """Một clip lỗi được ghi lại bằng loại lỗi và tính như không nghe được gì."""
    from meeting_pipeline.engines.base import read_wav

    audio = read_wav(path)
    start = time.perf_counter()
    try:
        text, words, engine = transcribe(audio)
        error = None
    except Exception as e:
        text, words, engine, error = "", None, "", type(e).__name__
    seconds = round(time.perf_counter() - start, 3)
    return {
        "text": text,
        "words": words,
        "engine": engine,
        "error": error,
        "audio_sec": round(audio.duration_sec, 3),
        "proc_sec": seconds,
    }


def run_clips(transcribe: Transcribe, suite: str, out: Path) -> None:
    _, rows = cm.read_manifest(suites.manifest(suite))
    with tempfile.TemporaryDirectory() as tmp:
        for row in pending(rows, out):
            wav = Path(tmp) / "audio.wav"
            suites._convert(suites.DATASETS / row["audio_path"], wav)
            result = _timed(transcribe, wav)
            result.pop("words")
            _append(out, {"id": row["id"], **result})


def run_long(transcribe: Transcribe, out: Path) -> None:
    """File ghép dài: lời của cả file được chia về từng clip để chấm như bộ vimd."""
    from asr_split import split_by_clip

    folder = suites.RAW / "bench_long"
    layout = json.loads((folder / "layout.json").read_text(encoding="utf-8"))
    for name, spans in layout.items():
        todo = pending([{"id": clip} for clip, _, _ in spans], out)
        if not todo:
            continue
        result = _timed(transcribe, folder / f"{name}.wav")
        texts = split_by_clip(result.pop("words") or [], [tuple(s) for s in spans])
        for item in todo:
            _append(out, {**result, "id": item["id"], "text": texts[item["id"]], "file": name})


def quality(spec: dict, planned: list[tuple]) -> None:
    planned = unfinished(planned)
    if not planned:
        return
    transcribe = ENGINES[spec["engine"]](spec)
    env = environment(spec)
    for system, suite, repeat in planned:
        out = run_file(suite, system, repeat)
        start = time.perf_counter()
        if suite == "long":
            run_long(transcribe, out)
        else:
            run_clips(transcribe, suite, out)
        _write_json(meta_file(system, suite, repeat), env)
        print(f"{system} {suite} r{repeat}: {time.perf_counter() - start:.0f} s", flush=True)


def _family() -> list[int]:
    """Process này và các process con trực tiếp (llama-server)."""
    me = os.getpid()
    children = Path(f"/proc/{me}/task/{me}/children").read_text().split()
    return [me, *map(int, children)]


def _peak_rss_mb() -> float:
    """Tổng RSS đỉnh, do kernel ghi lại cho từng process."""
    total = 0.0
    for pid in _family():
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                total += int(line.split()[1]) / 1024
    return total


def _smi(query: str) -> str:
    try:
        return subprocess.run(
            ["nvidia-smi", query, "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _cards_mb() -> float:
    """VRAM đang dùng trên mọi card, của mọi process."""
    return sum(float(v) for v in _smi("--query-gpu=memory.used").split() if v.isdigit())


def vram_in_use(apps: dict[int, float], family: list[int], whole_card: float | None) -> float:
    """VRAM của các process trong `family`; có `whole_card` thì lấy mức tăng của cả card."""
    return sum(apps.get(pid, 0.0) for pid in family) if whole_card is None else whole_card


def _vram_mb(baseline: float) -> float:
    grown = max(0.0, _cards_mb() - baseline) if WHOLE_CARD else None
    apps = parse_nvidia_apps(_smi("--query-compute-apps=pid,used_memory"))
    return vram_in_use(apps, _family(), grown)


def speed(spec: dict) -> None:
    """Đã đo thì giữ kết quả; muốn đo lại thì xóa file trong `runs/speed/`."""
    if speed_file(spec["id"]).exists():
        return
    env = environment(spec)
    baseline = _cards_mb()
    start = time.perf_counter()
    transcribe = ENGINES[spec["engine"]](spec)
    load_sec = time.perf_counter() - start

    peak, done = [0.0], threading.Event()

    def sample() -> None:
        while not done.wait(SAMPLE_SEC):
            peak[0] = max(peak[0], _vram_mb(baseline))

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    audio = suites.RAW / "bench_speed" / "speed.wav"
    results = [_timed(transcribe, audio) for _ in range(SPEED_RUNS)]
    done.set()
    sampler.join(timeout=5)

    seconds = [r["proc_sec"] for r in results]
    audio_sec = results[0]["audio_sec"]
    env["pressure_after"] = system_pressure()
    env["speed"] = {
        "audio_sec": audio_sec,
        "load_sec": round(load_sec, 1),
        "proc_sec": seconds,
        "rtf": round(statistics.median(seconds) / audio_sec, 4),
        "peak_vram_mb": round(peak[0]),
        "vram_of": "cả card, trừ mức ban đầu" if WHOLE_CARD else "process",
        "peak_rss_mb": round(_peak_rss_mb()),
        "errors": [r["error"] for r in results if r["error"]],
    }
    _write_json(speed_file(spec["id"]), env)
    print(f"{spec['id']}: {env['speed']}", flush=True)


def main(argv: list[str] | None = None) -> int:
    systems = load_systems()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=("quality", "speed", "left"))
    parser.add_argument("--systems", nargs="+", choices=list(systems), default=list(systems))
    parser.add_argument("--suites", nargs="+", choices=SUITES, default=list(SUITES))
    args = parser.parse_args(argv)

    if args.mode == "left":
        for system, suite, repeat in unfinished(jobs(systems, args.suites, args.systems)):
            print(f"chưa xong: {system} {suite} r{repeat}")
        for system in args.systems:
            if not speed_file(system).exists():
                print(f"chưa đo tốc độ: {system}")
        return 0

    if len(args.systems) > 1:
        failed = []
        for system in args.systems:
            command = [sys.executable, __file__, args.mode, "--systems", system]
            done = subprocess.run([*command, "--suites", *args.suites])
            if done.returncode:
                failed.append(system)
        if failed:
            print(f"không chạy được: {', '.join(failed)}", file=sys.stderr)
        return 1 if failed else 0

    spec = systems[args.systems[0]]
    if args.mode == "speed":
        speed(spec)
    else:
        quality(spec, jobs(systems, args.suites, [spec["id"]]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
