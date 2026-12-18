"""Định dạng JSON giữa server suy luận và engine từ xa."""

import json
import math

import pytest

from meeting_pipeline.inference import wire
from meeting_pipeline.stages.asr_post import RawSegment, RawWord

SEGMENTS = [
    RawSegment(
        start=0.5,
        end=2.25,
        text=" Xin chào cả tổ.",
        avg_logprob=-0.25,
        no_speech_prob=0.01,
        compression_ratio=1.4,
        words=(RawWord("Xin", 0.5, 0.9, 0.98), RawWord("chào", 0.9, 1.2, None)),
    ),
    RawSegment(start=3.0, end=4.0, text="Hết."),
]


def test_segments_survive_a_json_round_trip():
    data = json.loads(json.dumps(wire.segments_to_json(SEGMENTS), allow_nan=False))
    assert wire.segments_from_json(data) == SEGMENTS


def test_non_finite_scores_become_null_so_the_json_stays_valid():
    seg = RawSegment(0.0, 1.0, "a", avg_logprob=math.nan, words=(RawWord("a", 0.0, 1.0, math.inf),))
    data = wire.segments_to_json([seg])
    json.dumps(data, allow_nan=False)
    assert data[0]["avg_logprob"] is None and data[0]["words"][0]["p"] is None


@pytest.mark.parametrize(
    "data",
    [
        None,
        {"segments": []},
        ["x"],
        [{"end": 1.0, "text": "thiếu start"}],
        [{"start": "0", "end": 1.0, "text": "start là chuỗi"}],
        [{"start": True, "end": 1.0, "text": "start là bool"}],
        [{"start": 0.0, "end": float("nan"), "text": "end không hữu hạn"}],
        [{"start": 0.0, "end": 1.0, "text": None}],
        [{"start": 0.0, "end": 1.0, "text": "a", "words": [{"w": "a", "s": 0.0}]}],
        [{"start": 0.0, "end": 1.0, "text": "a", "words": "a"}],
    ],
)
def test_malformed_segments_raise_value_error_without_the_text(data):
    with pytest.raises(ValueError) as info:
        wire.segments_from_json(data)
    assert "thiếu start" not in str(info.value)


def test_turns_survive_a_json_round_trip():
    turns = [(0.0, 1.5, "SPEAKER_00"), (1.5, 3.0, "SPEAKER_01")]
    assert wire.turns_from_json(json.loads(json.dumps(wire.turns_to_json(turns)))) == turns


@pytest.mark.parametrize(
    "data", [None, "x", [[0.0, 1.0]], [[0.0, "1", "A"]], [[0.0, 1.0, 5]], [0.0]]
)
def test_malformed_turns_raise_value_error(data):
    with pytest.raises(ValueError):
        wire.turns_from_json(data)
