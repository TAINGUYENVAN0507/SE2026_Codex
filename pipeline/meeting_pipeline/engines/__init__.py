"""Adapter cho model AI. Stage gọi `asr_engine()`, `vad_engine()`; test thay hai hàm này."""

import os

from meeting_pipeline.engines.base import (
    AsrEngine,
    DiarizeEngine,
    VadEngine,
    WavAudio,
    read_wav,
)

# Model ASR thứ hai sửa từ cho Whisper (ADR-0005). Tắt bằng `ASR_SECOND=none`.
SECOND_ASR_DEFAULT = "gipformer"


def second_asr() -> str:
    """Model ASR chạy kèm Whisper theo `ASR_SECOND`: `gipformer` hoặc `none`."""
    value = (os.environ.get("ASR_SECOND") or SECOND_ASR_DEFAULT).strip().lower()
    if value not in ("gipformer", "none"):
        raise ValueError("ASR_SECOND chỉ nhận: gipformer, none")
    return value


def local_asr_engine() -> AsrEngine:
    from meeting_pipeline.engines.whisper import FasterWhisperAsr, WhisperConfig

    whisper = FasterWhisperAsr(WhisperConfig.from_env())
    if second_asr() == "none":
        return whisper
    from meeting_pipeline.engines.dual import DualAsr
    from meeting_pipeline.engines.gipformer import GipformerConfig, GipformerWords

    return DualAsr(whisper, GipformerWords(GipformerConfig.from_env()))


def vad_engine() -> VadEngine:
    from meeting_pipeline.engines.whisper import SileroVad

    return SileroVad()


def local_diarize_engine() -> DiarizeEngine:
    from meeting_pipeline.engines.pyannote import PyannoteConfig, PyannoteDiarizer

    return PyannoteDiarizer(PyannoteConfig.from_env())


def asr_engine() -> AsrEngine:
    """Engine của stage asr: server suy luận khi có `INFERENCE_URL`, ngược lại chạy tại chỗ."""
    from meeting_pipeline.engines.remote import RemoteAsr, config_or_local

    config = config_or_local()
    return RemoteAsr(config, local_asr_engine) if config else local_asr_engine()


def diarize_engine() -> DiarizeEngine:
    from meeting_pipeline.engines.remote import RemoteDiarizer, config_or_local

    config = config_or_local()
    return RemoteDiarizer(config, local_diarize_engine) if config else local_diarize_engine()


def clear_model_caches() -> None:
    """Bỏ model đang giữ trong process (test, hoặc khi cần giải phóng VRAM)."""
    from meeting_pipeline.engines import gipformer, pyannote, whisper

    gipformer.load_recognizer.cache_clear()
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
    "local_asr_engine",
    "local_diarize_engine",
    "read_wav",
    "second_asr",
    "vad_engine",
]
