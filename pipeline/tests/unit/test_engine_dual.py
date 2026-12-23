"""Test engine ghép: hai model giả, kiểm tra ghép và mọi đường lùi về Whisper."""

import logging
import threading
import time

import pytest

from meeting_pipeline import engines
from meeting_pipeline.engines.base import WavAudio
from meeting_pipeline.engines.dual import BUDGET_RATIO, BUDGET_SEC, DualAsr
from meeting_pipeline.errors import ErrorCode, TransientPipelineError
from meeting_pipeline.runner import GPU_TIMEOUTS
from meeting_pipeline.schemas import Stage
from meeting_pipeline.stages.asr_post import RawSegment, RawWord


def words(text):
    return tuple(RawWord(f" {w}", i * 0.3, (i + 1) * 0.3, 0.9) for i, w in enumerate(text.split()))


SEGMENT = RawSegment(start=0, end=0.9, text=" Của học nhé.", words=words("Của học nhé."))
AUDIO = WavAudio(path=None, sample_rate=16000, num_frames=16000)


class Primary:
    name = "whisper"

    def __init__(self, result=(SEGMENT,), error=None):
        self.result, self.error, self.warm = list(result), error, 0

    def warm_up(self):
        self.warm += 1

    def transcribe(self, audio, progress):
        progress(1.0)
        if self.error:
            raise self.error
        return self.result


class Second:
    name = "gip"

    def __init__(self, text="cuộc họp nhé", error=None, wait=0.0):
        self.text, self.error, self.wait, self.stopped = text, error, wait, False

    def warm_up(self):
        if self.error:
            raise self.error

    def words(self, audio, stop):
        if self.error:
            raise self.error
        self.stopped = stop.wait(self.wait) if self.wait else False
        return list(words(self.text))


def test_words_of_both_models_are_merged():
    engine = DualAsr(Primary(), Second())
    [segment] = engine.transcribe(AUDIO, lambda v: None)
    assert segment.text == "Cuộc họp nhé."
    assert engine.name == "whisper+gip"


@pytest.mark.parametrize("error", [RuntimeError("cuộc họp mật"), ImportError("sherpa_onnx")])
def test_second_model_failure_returns_whisper_and_logs_only_the_type(error, caplog):
    engine = DualAsr(Primary(), Second(error=error))
    with caplog.at_level(logging.INFO):
        assert engine.transcribe(AUDIO, lambda v: None) == [SEGMENT]
    assert engine.name == "whisper"
    assert type(error).__name__ in caplog.text
    assert str(error) not in caplog.text


def test_failure_on_one_meeting_does_not_stick():
    second = Second(error=RuntimeError())
    engine = DualAsr(Primary(), second)
    engine.transcribe(AUDIO, lambda v: None)
    second.error = None
    engine.transcribe(AUDIO, lambda v: None)
    assert engine.name == "whisper+gip"


def test_slow_second_model_is_stopped_and_whisper_is_used():
    second = Second(wait=30)
    engine = DualAsr(Primary(), second, budget_sec=0.05, budget_ratio=0)
    start = time.monotonic()
    assert engine.transcribe(AUDIO, lambda v: None) == [SEGMENT]
    assert time.monotonic() - start < 5
    assert engine.name == "whisper"
    deadline = time.monotonic() + 5
    while not second.stopped and time.monotonic() < deadline:
        time.sleep(0.01)
    assert second.stopped


def test_second_model_budget_stays_below_the_stage_timeout():
    stage = GPU_TIMEOUTS[Stage.ASR]
    assert stage.base_sec > BUDGET_SEC and stage.per_audio_sec > BUDGET_RATIO


def test_whisper_error_is_raised_at_once_and_stops_the_second_model():
    second = Second(wait=30)
    error = TransientPipelineError(ErrorCode.OUT_OF_MEMORY, None, "hết bộ nhớ")
    start = time.monotonic()
    with pytest.raises(TransientPipelineError):
        DualAsr(Primary(error=error), second).transcribe(AUDIO, lambda v: None)
    assert time.monotonic() - start < 5


def test_merge_failure_returns_whisper(monkeypatch):
    def broken(segments, heard):
        raise ValueError("cuộc họp mật")

    monkeypatch.setattr("meeting_pipeline.engines.dual.fuse", broken)
    engine = DualAsr(Primary(), Second())
    assert engine.transcribe(AUDIO, lambda v: None) == [SEGMENT]
    assert engine.name == "whisper"


def test_warm_up_needs_only_whisper():
    primary = Primary()
    DualAsr(primary, Second(error=OSError())).warm_up()
    assert primary.warm == 1


def test_the_worker_thread_does_not_keep_the_process_alive():
    seen = []

    class Spy(Second):
        def words(self, audio, stop):
            seen.append(threading.current_thread().daemon)
            return []

    DualAsr(Primary(), Spy()).transcribe(AUDIO, lambda v: None)
    assert seen == [True]


def test_env_selects_the_second_model(monkeypatch):
    monkeypatch.setenv("ASR_SECOND", "gipformer")
    assert engines.local_asr_engine().name.endswith("+gipformer1.5-68M-rnnt:int8")
    monkeypatch.delenv("ASR_SECOND")
    assert engines.second_asr() == "gipformer"  # mặc định, ADR-0005
    monkeypatch.setenv("ASR_SECOND", "none")
    assert "+" not in engines.local_asr_engine().name
    monkeypatch.setenv("ASR_SECOND", "khac")
    with pytest.raises(ValueError, match="ASR_SECOND"):
        engines.local_asr_engine()
