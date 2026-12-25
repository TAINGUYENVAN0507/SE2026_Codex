"""Chia lời của một file ghép về từng clip. Chỉ dùng stdlib: chạy trong môi trường pipeline."""

from __future__ import annotations

from collections.abc import Sequence

Span = tuple[str, float, float]


def split_by_clip(words: Sequence[tuple[str, float, float]], spans: Sequence[Span]) -> dict:
    """Chia các từ của một file ghép về từng clip theo điểm giữa của từ.

    Từ rơi vào khoảng lặng giữa hai clip thì thuộc clip gần hơn, nên không từ nào bị bỏ.
    """
    heard: dict[str, list[str]] = {clip: [] for clip, _, _ in spans}
    for text, start, end in words:
        middle = (start + end) / 2
        clip = min(spans, key=lambda s: max(s[1] - middle, middle - s[2], 0.0))[0]
        heard[clip].append(text.strip())
    return {clip: " ".join(parts) for clip, parts in heard.items()}
