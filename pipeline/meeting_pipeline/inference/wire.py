"""JSON giữa server suy luận và `engines.remote`.

Phía đọc không tin dữ liệu nhận được: sai kiểu hay thiếu trường thì `ValueError`, để engine từ xa
coi là lỗi remote. Thông điệp lỗi không chứa nội dung transcript (PRIV-10).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from meeting_pipeline.stages.asr_post import RawSegment, RawWord

Turn = tuple[float, float, str]


def _score(value: float | None) -> float | None:
    """Xác suất của model; NaN và vô cực không có trong JSON chuẩn nên thành null."""
    return float(value) if value is not None and math.isfinite(value) else None


def segments_to_json(segments: Sequence[RawSegment]) -> list[dict[str, Any]]:
    return [
        {
            "start": float(seg.start),
            "end": float(seg.end),
            "text": seg.text,
            "avg_logprob": _score(seg.avg_logprob),
            "no_speech_prob": _score(seg.no_speech_prob),
            "compression_ratio": _score(seg.compression_ratio),
            "words": [
                {"w": w.w, "s": float(w.s), "e": float(w.e), "p": _score(w.p)} for w in seg.words
            ],
        }
        for seg in segments
    ]


def turns_to_json(turns: Sequence[Turn]) -> list[list[Any]]:
    return [[float(start), float(end), label] for start, end, label in turns]


def _items(value: Any, what: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{what} không phải danh sách")
    return value


def _field(obj: Any, key: str) -> Any:
    if not isinstance(obj, dict) or key not in obj:
        raise ValueError(f"thiếu trường {key}")
    return obj[key]


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"{what} không phải số hữu hạn")
    return float(value)


def _optional_number(value: Any, what: str) -> float | None:
    return None if value is None else _number(value, what)


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} không phải chuỗi")
    return value


def segments_from_json(data: Any) -> list[RawSegment]:
    return [
        RawSegment(
            start=_number(_field(seg, "start"), "start"),
            end=_number(_field(seg, "end"), "end"),
            text=_text(_field(seg, "text"), "text"),
            avg_logprob=_optional_number(seg.get("avg_logprob"), "avg_logprob"),
            no_speech_prob=_optional_number(seg.get("no_speech_prob"), "no_speech_prob"),
            compression_ratio=_optional_number(seg.get("compression_ratio"), "compression_ratio"),
            words=tuple(
                RawWord(
                    w=_text(_field(word, "w"), "w"),
                    s=_number(_field(word, "s"), "s"),
                    e=_number(_field(word, "e"), "e"),
                    p=_optional_number(word.get("p"), "p"),
                )
                for word in _items(seg.get("words", []), "words")
            ),
        )
        for seg in _items(data, "segments")
    ]


def turns_from_json(data: Any) -> list[Turn]:
    turns = []
    for item in _items(data, "turns"):
        if not isinstance(item, list) or len(item) != 3:
            raise ValueError("lượt nói phải có 3 phần tử")
        turns.append((_number(item[0], "start"), _number(item[1], "end"), _text(item[2], "nhãn")))
    return turns
