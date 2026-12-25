"""Vẽ hai biểu đồ cho báo cáo từ `summary.json` (SVG, không cần thư viện vẽ).

    cd evaluation && uv run python benchmark/charts.py results/2026-12-25

Ghi `before_after.svg` và `models.svg` cạnh `summary.json`.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIDTH = 1120
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
STRONG, CONTEXT = "#257de0", "#9c9c9c"

SUITES = {
    "fleurs": "Giọng đọc",
    "vimd": "Nói tự nhiên, 63 tỉnh",
    "noisy": "Micro xa, ồn, vang",
}
LACKS = {
    "K1": "chạy ổn trên 4 GB",
    "K2": "tốc độ",
    "K3": "mốc từng từ",
    "K4": "dấu câu",
    "K5": "giấy phép mở",
}


def percent(value: float, digits: int = 2) -> str:
    return f"{100 * value:.{digits}f} %".replace(".", ",")


def _text(x: float, y: float, content: str, *, size=17, fill=INK, anchor="start", bold=False):
    weight = ' font-weight="600"' if bold else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"'
        f' text-anchor="{anchor}"{weight} stroke="#ffffff" stroke-width="5"'
        f' paint-order="stroke">{escape(content)}</text>'
    )


def _page(height: int, title: str, subtitle: str, body: list[str]) -> str:
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}"'
            f' width="{WIDTH}" height="{height}" role="img" aria-label="{escape(title)}"'
            " font-family=\"'Noto Sans','DejaVu Sans',Arial,sans-serif\">",
            f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
            _text(32, 46, title, size=25, bold=True),
            _text(32, 76, subtitle, size=16, fill=MUTED),
            *body,
            "</svg>\n",
        ]
    )


def _axis(left: float, scale: float, top: float, bottom: float, ticks: range) -> list[str]:
    marks = []
    for tick in ticks:
        x = left + tick / 100 * scale
        colour = AXIS if tick == 0 else GRID
        marks.append(f'<path d="M{x:.1f} {top}V{bottom}" stroke="{colour}" stroke-width="1"/>')
        marks.append(_text(x, bottom + 24, f"{tick} %", size=14, fill=MUTED, anchor="middle"))
    return marks


def before_after(data: Mapping) -> str:
    left, scale, top, row = 270, 560 / 0.14, 142, 74
    bottom = top + row * len(SUITES)
    body = [
        f'<circle cx="40" cy="106" r="7" fill="{CONTEXT}"/>',
        _text(54, 112, "Chỉ Whisper large-v3-turbo", size=16),
        f'<circle cx="300" cy="106" r="7" fill="{STRONG}"/>',
        _text(314, 112, "Ghép thêm Gipformer (sản phẩm hiện tại)", size=16),
        *_axis(left, scale, top, bottom, range(0, 15, 2)),
    ]
    for n, (suite, label) in enumerate(SUITES.items()):
        d, y = data["before_after"][suite], top + row * n + row / 2
        a, b = left + d["rate_a"] * scale, left + d["rate_b"] * scale
        body += [
            _text(32, y - 2, label, bold=True),
            _text(32, y + 20, f"{d['clips']} clip", size=14, fill=MUTED),
            f'<path d="M{b:.1f} {y}H{a:.1f}" stroke="{AXIS}" stroke-width="3"/>',
            f'<circle cx="{a:.1f}" cy="{y}" r="8" fill="{CONTEXT}"/>',
            f'<circle cx="{b:.1f}" cy="{y}" r="8" fill="{STRONG}"/>',
            _text(a + 16, y + 6, percent(d["rate_a"]), fill=MUTED),
            _text(b - 16, y + 6, percent(d["rate_b"]), anchor="end", bold=True),
            _text(WIDTH - 32, y + 6, f"giảm {percent(d['relative'], 1)} số lỗi", anchor="end"),
        ]
    return _page(
        bottom + 48,
        "Ghép Gipformer giảm hơn một phần ba số lỗi",
        "WER (tỷ lệ từ sai), càng thấp càng tốt",
        body,
    )


def models(data: Mapping, names: Mapping[str, str]) -> str:
    found = data["models"]
    scores, facts, order = found["scores"]["vimd"], found["facts"], found["ranks"]["vimd"]
    left, scale, top, row = 250, 400 / 0.24, 146, 34
    bottom = top + row * len(order)
    body = [
        f'<rect x="32" y="99" width="14" height="14" rx="3" fill="{STRONG}"/>',
        _text(54, 112, "Đủ tiêu chí làm model chính", size=16),
        f'<rect x="310" y="99" width="14" height="14" rx="3" fill="{CONTEXT}"/>',
        _text(332, 112, "Thiếu ít nhất một tiêu chí", size=16),
        _text(790, 136, "RTF", size=14, fill=MUTED, anchor="end"),
        *_axis(left, scale, top, bottom, range(0, 25, 4)),
    ]
    for n, system in enumerate(order):
        y, chosen = top + row * n + row / 2, system == found["pick"]["system"]
        wide, lacks = scores[system]["wer"] * scale, facts[system]["failures"]
        end = left + wide
        note = "thiếu " + ", ".join(LACKS[k] for k in lacks) if lacks else "đủ tiêu chí"
        body += [
            _text(left - 12, y + 6, names[system], size=16, anchor="end", bold=chosen),
            f'<path d="M{left} {y - 10}H{end - 4:.1f}q4 0 4 4v12q0 4 -4 4H{left}Z"'
            f' fill="{CONTEXT if lacks else STRONG}"/>',
            _text(end + 10, y + 6, percent(scores[system]["wer"]), size=16, bold=chosen),
            _text(
                790,
                y + 6,
                f"{facts[system]['rtf']:.3f}".replace(".", ","),
                size=15,
                fill=MUTED,
                anchor="end",
            ),
            _text(812, y + 6, note + (", được chọn" if chosen else ""), size=15, bold=chosen),
        ]
    return _page(
        bottom + 48,
        "Whisper large-v3-turbo phù hợp nhất, dù WER không thấp nhất",
        "WER trên giọng nói tự nhiên. RTF đo trên GPU T4; Gipformer và Zipformer chạy bằng CPU",
        body,
    )


def main(folder: Path) -> int:
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import run_systems

    data = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    names = {key: spec["name"] for key, spec in run_systems.load_systems().items()}
    (folder / "before_after.svg").write_text(before_after(data), encoding="utf-8")
    (folder / "models.svg").write_text(models(data, names), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(HERE / sys.argv[1]) if len(sys.argv) == 2 else __doc__)
