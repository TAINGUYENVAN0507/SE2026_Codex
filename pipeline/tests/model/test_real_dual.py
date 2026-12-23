"""Gipformer thật (ADR-0005): audio lạ không làm hỏng job, câu thật ra đúng từ. Chạy CPU.

uv run pytest -m model tests/model/test_real_dual.py
"""

import subprocess
import threading
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("sherpa_onnx")
np = pytest.importorskip("numpy")
pytestmark = pytest.mark.model

from meeting_pipeline.engines.base import read_wav  # noqa: E402
from meeting_pipeline.engines.gipformer import GipformerConfig, GipformerWords  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
FLEURS_CLIP = REPO / "evaluation/datasets/raw/fleurs_vi_test_audio/test/13695736044714235367.wav"
RATE = 16000


def write(path: Path, samples) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def everything(audio):
    """VAD giả coi cả file là lời nói, để model phải nhận cả tiếng ồn và đoạn cực ngắn."""
    return [(0.0, audio.duration_sec)]


@pytest.mark.parametrize("seconds", [0.01, 0.1, 0.4, 8.0])
@pytest.mark.parametrize("level", [0.0, 0.3])
def test_noise_silence_and_tiny_regions_do_not_crash(tmp_path, seconds, level):
    noise = np.random.default_rng(1).normal(0, 1, int(seconds * RATE)) * level
    audio = read_wav(write(tmp_path / "audio.wav", noise))
    engine = GipformerWords(GipformerConfig(), vad=SimpleNamespace(speech_regions=everything))
    words = engine.words(audio, threading.Event())
    sure = [w for w in words if (w.p or 0) >= 0.6]
    assert len(sure) < 3  # dưới ngưỡng để dựng lại một đoạn (fusion.MIN_RECOVERED_WORDS)


def test_real_speech_gives_the_right_words(tmp_path):
    if not FLEURS_CLIP.exists():
        pytest.skip("chưa tải FLEURS: evaluation/datasets/download.py fleurs_vi_test_audio")
    path = tmp_path / "audio.wav"
    command = ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(FLEURS_CLIP)]
    subprocess.run([*command, "-c:a", "pcm_s16le", str(path)], check=True)
    words = GipformerWords(GipformerConfig()).words(read_wav(path), threading.Event())
    text = "".join(w.w for w in words)
    assert "con số cắt giảm" in text and "nền kinh tế trung quốc" in text
    assert [w.s for w in words] == sorted(w.s for w in words)
