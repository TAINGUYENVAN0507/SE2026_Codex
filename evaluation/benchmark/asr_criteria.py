"""Tiêu chí "phù hợp" và luật chọn model, chốt trước khi chạy benchmark (xem PROTOCOL.md)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

# Card demo có 4096 MiB và màn hình cũng dùng chung.
MAX_VRAM_MB = 3800.0
# Mục tiêu của kế hoạch (giả định S6): audio 60 phút xong trong 30 phút. Các stage khác mất
# 252 giây (performance/results/2026-10-29_gtx1650ti-gpu-diarize-60m), còn 1548 giây cho ASR.
MAX_RTF = 0.43
# Ít nhất một nửa mật độ dấu câu của transcript tham chiếu.
MIN_MARKS_RATIO = 0.5

CRITERIA = {
    "K1": f"chạy hết mọi clip, không lỗi, VRAM đỉnh không quá {MAX_VRAM_MB:.0f} MiB (GPU demo có 4 GB)",
    "K2": f"RTF không quá {MAX_RTF} trên máy đo: audio 60 phút xử lý xong trong 30 phút",
    "K3": "có mốc thời gian từng từ, để gán người nói và bấm vào câu để nghe lại",
    "K4": "transcript có dấu câu, chữ hoa đầu câu, đọc được ngay",
    "K5": "giấy phép mở, dùng làm model chính không bị giới hạn phi thương mại",
}


@dataclass(frozen=True)
class Facts:
    rtf: float
    vram_mb: float
    failed: int
    word_timestamps: bool
    marks_ratio: float
    mixed_case: bool
    open_licence: bool


def check(f: Facts) -> list[str]:
    """Mã các tiêu chí không đạt; rỗng là đạt hết."""
    passed = {
        "K1": f.failed == 0 and f.vram_mb <= MAX_VRAM_MB,
        "K2": f.rtf <= MAX_RTF,
        "K3": f.word_timestamps,
        "K4": f.mixed_case and f.marks_ratio >= MIN_MARKS_RATIO,
        "K5": f.open_licence,
    }
    return [code for code, ok in passed.items() if not ok]


@dataclass(frozen=True)
class Pick:
    system: str | None
    lowest_overall: str
    tied: list[str]


def recommend(
    failures: Mapping[str, Sequence[str]],
    wer: Mapping[str, float],
    tied: Callable[[str, str], bool],
    rtf: Mapping[str, float],
) -> Pick:
    """Trong các model đạt hết tiêu chí, lấy WER thấp nhất; hòa thì lấy model nhanh hơn.

    `tied(a, b)`: khoảng tin cậy 95 % của hiệu WER chứa 0, tức chưa phân biệt được.
    """
    lowest = min(wer, key=wer.__getitem__)
    qualified = sorted((s for s in failures if not failures[s]), key=wer.__getitem__)
    if not qualified:
        return Pick(None, lowest, [])
    first = qualified[0]
    group = [first, *(s for s in qualified[1:] if tied(first, s))]
    if len(group) == 1:
        return Pick(first, lowest, [])
    return Pick(min(group, key=rtf.__getitem__), lowest, sorted(group))
