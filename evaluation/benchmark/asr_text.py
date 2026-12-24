"""Các phép đo trên text ngoài WER chuẩn hóa: đúng nguyên văn, dấu câu."""

from __future__ import annotations

import re
from collections.abc import Iterable

from metrics import word_counts
from vi_normalize import normalize

# Số có dấu chấm hoặc phẩy ở giữa ("3.5", "1.000") là một token; dấu câu là token riêng.
_TOKEN = re.compile(r"\d+(?:[.,:/]\d+)*|\w+|[^\w\s]")
_MARK = re.compile(r"[.,?!;:…](?!\d)")


def verbatim_errors(reference: str, hypothesis: str) -> tuple[int, int]:
    """(số lỗi, số token) khi giữ nguyên chữ hoa, dấu câu và chữ số."""
    ref, hyp = (" ".join(_TOKEN.findall(t)) for t in (reference, hypothesis))
    counts = word_counts(ref, hyp)
    return counts.errors, counts.ref_len


def marks_per_100_words(texts: Iterable[str]) -> float:
    """Số dấu câu trên 100 từ. Dấu chấm trong số ("3.5") không tính."""
    marks = words = 0
    for text in texts:
        marks += len(_MARK.findall(text))
        words += len(text.split())
    return 100 * marks / words if words else 0.0


def leftover_digits(text: str) -> int:
    """Số token còn chữ số sau khi chuẩn hóa ("5km"): reference viết bằng chữ sẽ tính là lỗi."""
    return sum(any(c.isdigit() for c in token) for token in normalize(text).split())
