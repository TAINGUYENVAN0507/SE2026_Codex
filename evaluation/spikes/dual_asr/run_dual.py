"""Whisper, Gipformer và bản ghép trên cùng các clip của một manifest (ADR-0005).

Dùng đúng engine của pipeline, nên chạy bằng môi trường của `pipeline/`:

    cd pipeline && uv sync --extra asr
    uv run python ../evaluation/spikes/dual_asr/run_dual.py \\
      --manifest manifest-fleurs-heldout.csv --tag heldout

Mỗi clip chạy Whisper (GPU) rồi Gipformer (CPU) một lần; bản ghép là `fuse()` trên hai kết quả đó.
Ghi vào `runs/<tag>-<whisper|gipformer|dual>/`:

- `hyp.jsonl`: `{"id", "text", "audio_sec", "proc_sec"}`, đúng định dạng `wer/run_wer.py` nhận.
  Whisper và bản ghép đã qua hậu xử lý của stage asr (lọc hallucination).
- `meta.json`: model, version, tổng thời gian, RTF.
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import subprocess
import tempfile
import threading
import time
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASETS = HERE.parents[1] / "datasets"
PACKAGES = ("faster-whisper", "ctranslate2", "sherpa-onnx", "onnxruntime")


def to_wav(source: Path, target: Path) -> None:
    """WAV 16 kHz mono s16 như đầu ra của stage preprocess."""
    subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source)]
        + ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(target)],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="manifest.csv", help="tên file trong datasets/")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--limit", type=int, help="chỉ chạy N clip đầu, để thử nhanh")
    args = parser.parse_args()

    # Import trong hàm: môi trường của evaluation/ (và CI) không có package pipeline.
    from meeting_pipeline.engines.base import read_wav
    from meeting_pipeline.engines.fusion import fuse
    from meeting_pipeline.engines.gipformer import MODEL_REVISION, GipformerConfig, GipformerWords
    from meeting_pipeline.engines.whisper import FasterWhisperAsr, WhisperConfig
    from meeting_pipeline.stages.asr_post import filter_hallucinations, normalize_segments

    def text_of(segments, duration: float) -> str:
        kept, _ = filter_hallucinations(normalize_segments(segments, duration))
        return " ".join(s.text for s in kept)

    with (DATASETS / args.manifest).open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if "wer" in r["purpose"].split(";") and r["ref_path"]]
    rows = sorted(rows, key=lambda r: r["id"])[: args.limit]

    whisper = FasterWhisperAsr(WhisperConfig.from_env())
    gipformer = GipformerWords(GipformerConfig.from_env())
    whisper.warm_up()
    gipformer.warm_up()
    names = {
        "whisper": whisper.name,
        "gipformer": gipformer.name,
        "dual": f"{whisper.name}+{gipformer.name}",
    }
    lines: dict[str, list[dict]] = {name: [] for name in names}

    with tempfile.TemporaryDirectory() as tmp:
        for row in rows:
            path = Path(tmp) / "audio.wav"
            to_wav(DATASETS / row["audio_path"], path)
            audio = read_wav(path)
            t0 = time.perf_counter()
            segments = whisper.transcribe(audio, lambda _value: None)
            t1 = time.perf_counter()
            heard = gipformer.words(audio, threading.Event())
            t2 = time.perf_counter()
            merged = fuse(segments, heard)
            t3 = time.perf_counter()
            # Hai engine chạy song song trong pipeline: bản ghép tính theo engine chậm hơn.
            results = {
                "whisper": (text_of(segments, audio.duration_sec), t1 - t0),
                "gipformer": ("".join(w.w for w in heard).strip(), t2 - t1),
                "dual": (text_of(merged, audio.duration_sec), max(t1 - t0, t2 - t1) + t3 - t2),
            }
            for name, (text, seconds) in results.items():
                lines[name].append(
                    {
                        "id": row["id"],
                        "text": text,
                        "audio_sec": round(audio.duration_sec, 3),
                        "proc_sec": round(seconds, 3),
                    }
                )

    for name, model in names.items():
        out = HERE / "runs" / f"{args.tag}-{name}"
        out.mkdir(parents=True, exist_ok=True)
        with (out / "hyp.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(json.dumps(line, ensure_ascii=False) + "\n" for line in lines[name])
        audio_sec = sum(line["audio_sec"] for line in lines[name])
        proc_sec = sum(line["proc_sec"] for line in lines[name])
        meta = {
            "model": model,
            "gipformer_revision": None if name == "whisper" else MODEL_REVISION,
            "manifest": args.manifest,
            "clips": len(rows),
            "audio_sec": round(audio_sec, 1),
            "proc_sec": round(proc_sec, 1),
            "rtf": round(proc_sec / audio_sec, 3),
            "platform": platform.platform(),
            "python": platform.python_version(),
            **{package: metadata.version(package) for package in PACKAGES},
        }
        (out / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{out.name}: {len(rows)} clip, RTF {meta['rtf']}")


if __name__ == "__main__":
    main()
