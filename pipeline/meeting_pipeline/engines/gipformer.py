"""Model ASR thứ hai: Gipformer 1.5 (Zipformer RNN-T, 68M tham số), chạy CPU bằng sherpa-onnx.

Cài bằng `uv sync --extra asr`; thư viện chỉ được import trong hàm. Model chỉ sinh từ tiếng Việt
viết hoa toàn bộ, không dấu câu, số đọc thành chữ, nên không đứng một mình: `DualAsr` dùng nó để
sửa từ cho Whisper (ADR-0005).

Model © G-Group AI Lab, giấy phép CC BY-NC 4.0: chỉ dùng phi thương mại, phải ghi nguồn.

| Biến | Mặc định |
|---|---|
| `GIPFORMER_THREADS` | `4` |
"""

from __future__ import annotations

import functools
import math
import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from meeting_pipeline.engines.base import VadEngine, WavAudio, load_float32
from meeting_pipeline.engines.whisper import SileroVad
from meeting_pipeline.models import fetch_files
from meeting_pipeline.stages.asr_post import RawWord

MODEL_REPO = "g-group-ai-lab/gipformer1.5-68M-rnnt"
MODEL_REVISION = "c9afce3d7b1920daf60b32685e7aa3dca2c6fe52"
MODEL_FILES = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt")

# Mỗi lần giải mã một đoạn tối đa 20 giây; các đoạn sát nhau gộp lại cho có ngữ cảnh.
MAX_CHUNK_SEC = 20.0
MAX_GAP_SEC = 1.0
# Ngắn hơn mức này thì model báo lỗi vì không đủ khung hình, và cũng không chứa nổi một từ.
MIN_CHUNK_SEC = 0.1
# Token chỉ có mốc bắt đầu. Từ đứng trước khoảng lặng không kéo dài quá mức này.
MAX_WORD_SEC = 1.0

Region = tuple[float, float]


@dataclass(frozen=True)
class GipformerConfig:
    threads: int = 4

    @classmethod
    def from_env(cls) -> GipformerConfig:
        return cls(threads=int(os.environ.get("GIPFORMER_THREADS") or cls.threads))


@functools.lru_cache(maxsize=1)
def load_recognizer(config: GipformerConfig) -> Any:
    """Recognizer giữ lại trong process như Whisper. Lỗi khi nạp không được cache."""
    folder = fetch_files(MODEL_REPO, MODEL_REVISION, MODEL_FILES)
    import sherpa_onnx

    encoder, decoder, joiner, tokens = (str(folder / name) for name in MODEL_FILES)
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=encoder,
        decoder=decoder,
        joiner=joiner,
        tokens=tokens,
        num_threads=config.threads,
        decoding_method="modified_beam_search",
        max_active_paths=4,
    )


def group_regions(regions: Sequence[Region]) -> list[Region]:
    grouped: list[Region] = []
    for start, end in regions:
        if (
            grouped
            and start - grouped[-1][1] <= MAX_GAP_SEC
            and end - grouped[-1][0] <= MAX_CHUNK_SEC
        ):
            grouped[-1] = (grouped[-1][0], end)
        else:
            grouped.append((start, end))
    return grouped


def to_words(
    tokens: Sequence[str],
    starts: Sequence[float],
    log_probs: Sequence[float],
    offset: float,
    end: float,
) -> list[RawWord]:
    """Ghép token BPE thành từ viết thường. Token mở đầu một từ có khoảng trắng ở trước."""
    known = len(log_probs) == len(tokens)
    pieces: list[tuple[str, float, float]] = []  # chữ, thời điểm bắt đầu, log xác suất thấp nhất
    for n, (token, start) in enumerate(zip(tokens, starts, strict=True)):
        log_prob = log_probs[n] if known else 0.0
        text = token.replace("▁", " ")
        if text.startswith(" ") or not pieces:
            pieces.append((text.strip(), offset + start, log_prob))
        else:
            head, begin, lowest = pieces[-1]
            pieces[-1] = (head + text, begin, min(lowest, log_prob))
    words = []
    for n, (text, start, log_prob) in enumerate(pieces):
        if not text:
            continue
        following = pieces[n + 1][1] if n + 1 < len(pieces) else end
        stop = max(start, min(following, start + MAX_WORD_SEC))
        words.append(
            RawWord(
                w=f" {text.lower()}",
                s=start,
                e=stop,
                p=math.exp(min(log_prob, 0)) if known else None,
            )
        )
    return words


class GipformerWords:
    """Danh sách từ Gipformer nghe được. Các tham số hàm thay được trong test."""

    name = "gipformer1.5-68M-rnnt:int8"

    def __init__(
        self,
        config: GipformerConfig,
        recognizer_factory: Callable[[GipformerConfig], Any] = load_recognizer,
        vad: VadEngine | None = None,
        loader: Callable[[WavAudio], Any] = load_float32,
    ) -> None:
        self.config = config
        self._recognizer = recognizer_factory
        self._vad = vad or SileroVad(max_speech_duration_s=MAX_CHUNK_SEC)
        self._loader = loader

    def warm_up(self) -> None:
        self._recognizer(self.config)

    def words(self, audio: WavAudio, stop: threading.Event) -> list[RawWord]:
        recognizer = self._recognizer(self.config)
        samples, rate = self._loader(audio), audio.sample_rate
        words: list[RawWord] = []
        for start, end in group_regions(self._vad.speech_regions(audio)):
            if stop.is_set():
                break
            if end - start < MIN_CHUNK_SEC:
                continue
            stream = recognizer.create_stream()
            stream.accept_waveform(rate, samples[int(start * rate) : int(end * rate)])
            recognizer.decode_stream(stream)
            result = stream.result
            words += to_words(result.tokens, result.timestamps, result.ys_log_probs, start, end)
        return words
