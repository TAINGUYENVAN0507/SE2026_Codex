"""Adapter cho model AI. Stage gọi `asr_engine()`, `vad_engine()`; test thay hai hàm này."""

from meeting_pipeline.engines.base import (
    AsrEngine,
    DiarizeEngine,
    VadEngine,
    WavAudio,
    read_wav,
)


def local_asr_engine() -> AsrEngine:
    from meeting_pipeline.engines.whisper import FasterWhisperAsr, WhisperConfig

    return FasterWhisperAsr(WhisperConfig.from_env())


def vad_engine() -> VadEngine:
    from meeting_pipeline.engines.whisper import SileroVad

    return SileroVad()


def local_diarize_engine() -> DiarizeEngine:
    from meeting_pipeline.engines.pyannote import PyannoteConfig, PyannoteDiarizer

    return PyannoteDiarizer(PyannoteConfig.from_env())


def asr_engine() -> AsrEngine:
    """Engine của stage asr: server suy luận khi có `INFERENCE_URL`, ngược lại chạy tại chỗ."""
    from meeting_pipeline.engines.remote import RemoteAsr, RemoteConfig

    config = RemoteConfig.from_env()
    return RemoteAsr(config, local_asr_engine) if config else local_asr_engine()


def diarize_engine() -> DiarizeEngine:
    from meeting_pipeline.engines.remote import RemoteConfig, RemoteDiarizer

    config = RemoteConfig.from_env()
    return RemoteDiarizer(config, local_diarize_engine) if config else local_diarize_engine()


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
    "local_asr_engine",
    "local_diarize_engine",
    "read_wav",
    "vad_engine",
]
