"""Test adapter Gipformer bằng recognizer giả. Không cần sherpa-onnx hay model."""

import threading
from types import SimpleNamespace

import pytest

from meeting_pipeline.engines.base import WavAudio
from meeting_pipeline.engines.gipformer import (
    MODEL_FILES,
    MODEL_REPO,
    MODEL_REVISION,
    GipformerConfig,
    GipformerWords,
    group_regions,
    to_words,
)

RATE = 16000


class FakeStream:
    result = None

    def accept_waveform(self, rate, samples):
        self.samples = samples


class FakeRecognizer:
    """Mỗi đoạn trả cùng một câu hai từ; ghi lại độ dài các đoạn đã nhận."""

    def __init__(self):
        self.lengths = []

    def create_stream(self):
        return FakeStream()

    def decode_stream(self, stream):
        self.lengths.append(len(stream.samples))
        stream.result = SimpleNamespace(
            tokens=[" CUỘC", " H", "ỌP"], timestamps=[0.1, 0.5, 0.6], ys_log_probs=[0.0, -0.1, -0.7]
        )


def audio(tmp_path, seconds: float) -> WavAudio:
    return WavAudio(path=tmp_path / "audio.wav", sample_rate=RATE, num_frames=int(seconds * RATE))


def engine(regions, recognizer) -> GipformerWords:
    return GipformerWords(
        GipformerConfig(),
        recognizer_factory=lambda config: recognizer,
        vad=SimpleNamespace(speech_regions=lambda audio: regions),
        loader=lambda a: [0.0] * a.num_frames,
    )


def test_tokens_become_lowercase_words_with_time_and_lowest_probability():
    words = to_words([" HỌP", " R", "Ỉ"], [0.0, 1.0, 1.2], [-0.1, 0.0, -0.7], 10.0, 12.0)
    assert [w.w for w in words] == [" họp", " rỉ"]
    assert [(w.s, w.e) for w in words] == [(10.0, 11.0), (11.0, 12.0)]
    assert words[0].p == pytest.approx(0.905, abs=1e-3)
    assert words[1].p == pytest.approx(0.497, abs=1e-3)


def test_missing_probabilities_are_unknown():
    [word] = to_words([" HỌP"], [0.0], [], 0.0, 1.0)
    assert word.p is None


def test_word_before_a_pause_does_not_last_until_the_next_word():
    first, _ = to_words([" DẠ", " VÂNG"], [0.0, 5.0], [], 0.0, 6.0)
    assert first.e == 1.0


def test_regions_are_grouped_up_to_the_limit():
    regions = [(0.0, 5.0), (5.5, 9.0), (9.2, 24.0), (40.0, 41.0)]
    assert group_regions(regions) == [(0.0, 9.0), (9.2, 24.0), (40.0, 41.0)]


def test_words_carry_the_offset_of_their_region(tmp_path):
    fake = FakeRecognizer()
    words = engine([(1.0, 3.0), (10.0, 12.0)], fake).words(audio(tmp_path, 15), threading.Event())
    assert [w.w for w in words] == [" cuộc", " họp"] * 2
    assert [w.s for w in words] == pytest.approx([1.1, 1.5, 10.1, 10.5])
    assert fake.lengths == [2 * RATE, 2 * RATE]


def test_stop_ends_the_work_between_regions(tmp_path):
    fake, stop = FakeRecognizer(), threading.Event()
    stop.set()
    assert engine([(1.0, 3.0)], fake).words(audio(tmp_path, 5), stop) == []
    assert fake.lengths == []


def test_model_is_pinned():
    assert MODEL_REPO == "g-group-ai-lab/gipformer1.5-68M-rnnt"
    assert len(MODEL_REVISION) == 40
    assert set(MODEL_FILES) == {
        "encoder.int8.onnx",
        "decoder.int8.onnx",
        "joiner.int8.onnx",
        "tokens.txt",
    }


def test_region_too_short_for_the_model_is_skipped(tmp_path):
    fake = FakeRecognizer()
    words = engine([(0.0, 0.05), (3.0, 5.0)], fake).words(audio(tmp_path, 6), threading.Event())
    assert fake.lengths == [2 * RATE] and len(words) == 2
