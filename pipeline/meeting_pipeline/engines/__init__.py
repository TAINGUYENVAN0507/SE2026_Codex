"""Adapter cho model AI. Stage gọi `asr_engine()`, `vad_engine()`; test thay hai hàm này."""

from meeting_pipeline.engines.base import (
    AsrEngine,
    DiarizeEngine,
    VadEngine,
    WavAudio,
    read_wav,
)


def asr_engine() -> AsrEngine:
    from meeting_pipeline.engines.whisper import FasterWhisperAsr, WhisperConfig

    return FasterWhisperAsr(WhisperConfig.from_env())


def vad_engine() -> VadEngine:
    from meeting_pipeline.engines.whisper import SileroVad

    return SileroVad()


def diarize_engine() -> DiarizeEngine:
    from meeting_pipeline.engines.pyannote import PyannoteConfig, PyannoteDiarizer

    return PyannoteDiarizer(PyannoteConfig.from_env())


def clear_model_caches() -> None:
    """Bỏ model đang giữ trong process (test, hoặc khi cần giải phóng VRAM)."""
    from meeting_pipeline.engines import pyannote, whisper

    whisper.load_whisper_model.cache_clear()
    pyannote._cached_pipeline.cache_clear()


__all__ = [
    "AsrEngine",
    "DiarizeEngine",
    "VadEngine",
    "WavAudio",
    "asr_engine",
    "clear_model_caches",
    "diarize_engine",
    "read_wav",
    "vad_engine",
]
