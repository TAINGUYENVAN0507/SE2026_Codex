"""Chạy Whisper và model ASR thứ hai cùng lúc rồi ghép từng từ (`fusion.fuse`).

Whisper là model chính: lỗi của nó ném ra như khi chạy một mình. Model thứ hai chỉ để sửa từ, nên
mọi lỗi của nó (thiếu thư viện, chưa tải model, chạy quá lâu) đều lùi về kết quả của Whisper.
`name` sau `transcribe()` cho biết lần đó có ghép hay không.
"""

from __future__ import annotations

import logging
import threading
from typing import Protocol

from meeting_pipeline.engines.base import AsrEngine, ProgressFn, WavAudio
from meeting_pipeline.engines.fusion import fuse
from meeting_pipeline.stages.asr_post import RawSegment, RawWord

log = logging.getLogger(__name__)

# Chờ thêm sau khi Whisper xong: 30 giây cộng một nửa thời lượng audio.
GRACE_SEC = 30.0
GRACE_RATIO = 0.5


class WordEngine(Protocol):
    name: str

    def warm_up(self) -> None: ...

    def words(self, audio: WavAudio, stop: threading.Event) -> list[RawWord]:
        """Các từ nghe được theo thứ tự thời gian. Dừng sớm khi `stop` được đặt."""
        ...


class DualAsr:
    def __init__(
        self,
        primary: AsrEngine,
        second: WordEngine,
        grace_sec: float = GRACE_SEC,
        grace_ratio: float = GRACE_RATIO,
    ) -> None:
        self._primary = primary
        self._second = second
        self._grace_sec = grace_sec
        self._grace_ratio = grace_ratio
        self.name = self._merged_name()

    def _merged_name(self) -> str:
        return f"{self._primary.name}+{self._second.name}"

    def warm_up(self) -> None:
        """Nạp sẵn cả hai. Chỉ model chính bắt buộc phải nạp được."""
        warm = getattr(self._primary, "warm_up", None)
        if warm is not None:
            warm()
        try:
            self._second.warm_up()
        except Exception as e:
            self._report(type(e).__name__)

    def _report(self, reason: str) -> None:
        # Chỉ ghi loại lỗi: message của thư viện có thể chứa đường dẫn hoặc lời nói (PRIV-10).
        log.warning(
            "%s không dùng được (%s), chỉ dùng %s", self._second.name, reason, self._primary.name
        )

    def transcribe(self, audio: WavAudio, progress: ProgressFn) -> list[RawSegment]:
        stop = threading.Event()
        heard: list[RawWord] = []
        failure: list[str] = []

        def listen() -> None:
            try:
                heard.extend(self._second.words(audio, stop))
            except Exception as e:
                failure.append(type(e).__name__)

        # Daemon: một lần giải mã bị treo không giữ process lại.
        thread = threading.Thread(target=listen, daemon=True, name="asr-second")
        thread.start()
        try:
            segments = self._primary.transcribe(audio, progress)
            thread.join(self._grace_sec + self._grace_ratio * audio.duration_sec)
        finally:
            stop.set()

        if thread.is_alive():
            failure.append("TIMEOUT")
        if not failure:
            try:
                merged = fuse(segments, heard)
            except Exception as e:
                failure.append(type(e).__name__)
            else:
                self.name = self._merged_name()
                return merged
        self._report(failure[0])
        self.name = self._primary.name
        return segments
