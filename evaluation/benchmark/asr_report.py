"""Viết hai báo cáo Markdown từ `summary.json`. Mọi con số lấy từ kết quả đã chấm."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from asr_criteria import CRITERIA

SUITE_NAMES = {
    "fleurs": "Giọng đọc (`fleurs`)",
    "vimd": "Nói tự nhiên, 63 tỉnh (`vimd`)",
    "noisy": "Micro xa, ồn, vang (`noisy`)",
    "long": "File dài gần 10 phút (`long`)",
    "ggroup": "Clip ngắn của G-Group (`ggroup`)",
}
MAIN_SUITES = ("fleurs", "vimd")
GROUP_NAMES = {
    "region=North": "Miền Bắc",
    "region=Central": "Miền Trung",
    "region=South": "Miền Nam",
    "gender=0": "Giọng nữ",
    "gender=1": "Giọng nam",
    "condition=far_mic": "Micro đặt xa",
    "condition=babble4_snr10": "4 người nói chen, SNR 10 dB",
    "condition=reverb_rt60_0.8": "Phòng vang, RT60 0.8 giây",
    "domain=edu": "Giáo dục",
    "domain=tech": "Công nghệ",
    "domain=finance": "Tài chính",
    "domain=pubadmin": "Hành chính",
}


def pct(value: float | None) -> str:
    return "—" if value is None else f"{100 * value:.2f} %"


def _one(value: float) -> str:
    return f"{100 * value:.1f}"


def points(p: Mapping) -> str:
    low, high = p["points_ci"]
    return f"{100 * p['points']:+.2f} ({100 * low:+.2f} đến {100 * high:+.2f})"


def change(p: Mapping) -> str:
    """Mức thay đổi tương đối của số lỗi. Khoảng tin cậy chứa 0 thì nói rõ là chưa phân biệt."""
    if p["relative"] is None:
        return "—"
    value, (low, high) = p["relative"], p["relative_ci"]
    word = "giảm" if value >= 0 else "tăng"
    if p["points_ci"][0] <= 0 <= p["points_ci"][1]:
        return (
            f"chưa rõ khác biệt ({word} {_one(abs(value))} %, "
            f"khoảng {_one(low)} đến {_one(high)} %)"
        )
    if value < 0:
        low, high = -high, -low
    return f"{word} {_one(abs(value))} % ({_one(low)} đến {_one(high)} %)"


def verdict(failures: Sequence[str]) -> str:
    return f"Không đạt {', '.join(failures)}" if failures else "Đạt"


def _table(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _spread(runs: Sequence[Mapping]) -> str:
    return " / ".join(f"{100 * r['wer']:.2f}" for r in runs)


def before_after(data: Mapping[str, Mapping], facts: Mapping[str, Mapping]) -> str:
    main = [s for s in MAIN_SUITES if s in data]
    lines = [
        "# WER trước và sau khi ghép Gipformer",
        "",
        "Trước: Whisper `large-v3-turbo` chạy một mình (`ASR_SECOND=none`). Sau: cấu hình mặc định "
        "hiện tại, ghép thêm Gipformer. Cả hai chạy qua đúng engine của sản phẩm trên cùng các "
        "clip. Cách đo: [PROTOCOL.md](../../PROTOCOL.md).",
        "",
        "## Kết quả chính",
        "",
        *_table(
            ["Bộ dữ liệu", "Clip", "Từ", "Trước", "Sau", "Số lỗi thay đổi (khoảng tin cậy 95 %)"],
            [
                [
                    SUITE_NAMES[s],
                    data[s]["clips"],
                    data[s]["ref_tokens"],
                    pct(data[s]["rate_a"]),
                    f"**{pct(data[s]['rate_b'])}**",
                    f"**{change(data[s])}**",
                ]
                for s in main
            ],
        ),
        "",
        "WER là trung bình 3 lượt chạy. Các ngưỡng của luật ghép được chọn trên tập câu khác. Bản"
        " sửa ngày 2026-12-25 được tìm ra khi xem bộ `long` (ghép từ chính các clip `vimd`); trên clip"
        " ngắn nó chỉ đổi chữ ở một clip, bớt 3 lỗi (ADR 0005).",
        "",
        "## Các điều kiện khác",
        "",
        *_table(
            ["Bộ dữ liệu", "Clip", "Trước", "Sau", "Số lỗi thay đổi (khoảng tin cậy 95 %)"],
            [
                [SUITE_NAMES[s], d["clips"], pct(d["rate_a"]), pct(d["rate_b"]), change(d)]
                for s, d in data.items()
                if s not in main
            ],
        ),
        "",
        "Bộ `ggroup` do nhóm làm ra Gipformer công bố nên chỉ để tham khảo.",
        "",
        "## Chi tiết",
        "",
        *_table(
            ["Bộ", "Điểm WER giảm (95 %)", "Clip tốt hơn / bằng / kém", "Trước", "Sau"],
            [
                [
                    f"`{s}`",
                    points(d),
                    f"{d['better']} / {d['same']} / {d['worse']}",
                    _spread(d["runs_before"]),
                    _spread(d["runs_after"]),
                ]
                for s, d in data.items()
            ],
        ),
        "",
        "Hai cột cuối là WER (%) của từng lượt chạy.",
        "",
        *_table(
            ["Bộ", "Cấu hình", "Sai từ", "Thiếu từ", "Thừa từ", "CER", "WER không dấu"],
            [
                [
                    f"`{s}`",
                    name,
                    run["substitutions"],
                    run["deletions"],
                    run["insertions"],
                    pct(run["cer"]),
                    pct(run["wer_nodiac"]),
                ]
                for s, d in data.items()
                for name, run in (("Trước", d["runs_before"][0]), ("Sau", d["runs_after"][0]))
            ],
        ),
        "",
        "Bảng này lấy lượt chạy thứ nhất.",
        "",
        "## Theo nhóm",
        "",
        *_table(
            ["Bộ", "Nhóm", "Clip", "Trước", "Sau", "Số lỗi thay đổi"],
            [
                [
                    f"`{s}`",
                    GROUP_NAMES.get(g, g),
                    p["clips"],
                    pct(p["rate_a"]),
                    pct(p["rate_b"]),
                    change(p),
                ]
                for s, d in data.items()
                for g, p in d["groups"].items()
            ],
        ),
        "",
        "## Chi phí của việc ghép",
        "",
        *_table(
            ["Cấu hình", "RTF", "VRAM đỉnh", "RAM đỉnh"],
            [
                [
                    name,
                    f"{facts[i]['rtf']:.3f}",
                    f"{facts[i]['vram_mb']:.0f} MiB",
                    f"{facts[i]['rss_mb']:.0f} MB",
                ]
                for name, i in (("Trước", "before"), ("Sau", "after"))
            ],
        ),
        "",
        f"Số clip phải lùi về riêng Whisper vì Gipformer lỗi: "
        f"{sum(d['fallbacks'] for d in data.values())}.",
        "",
    ]
    return "\n".join(lines)


def models(data: Mapping, systems: Mapping[str, Mapping]) -> str:
    scores, facts, pick = data["scores"], data["facts"], data["pick"]
    order = data["ranks"]["vimd"]
    names = {i: s["name"] for i, s in systems.items()}

    def wer(suite: str, system: str) -> str:
        found = scores[suite].get(system)
        return pct(found["wer"]) if found else "—"

    ranked = [*order, "after"]
    lines = [
        "# So sánh các model nhận dạng mã nguồn mở",
        "",
        "Mọi model nghe cùng các clip, chấm cùng một cách, trên Kaggle (GPU Tesla T4). Tiêu "
        "chí và luật kết luận đã chốt trước khi chạy: [PROTOCOL.md](../../PROTOCOL.md).",
        "",
        "## Kết luận theo luật đã chốt",
        "",
        f"- **WER thấp nhất trên bộ nói tự nhiên:** {names[pick['lowest_overall']]}.",
        "- **Tốt nhất về WER** (đứng đầu rõ ràng trên cả hai bộ chính): "
        + (names[data["best_wer"]] if data["best_wer"] else "không model nào.")
        + ("." if data["best_wer"] else ""),
        "- **Phù hợp nhất làm model chính** (đạt đủ K1–K5, WER thấp nhất trên `vimd`): "
        + (f"**{names[pick['system']]}**." if pick["system"] else "không model nào đạt đủ."),
    ]
    if pick["tied"]:
        tied = ", ".join(names[i] for i in pick["tied"])
        lines.append(f"- Nhóm hòa, chọn theo tốc độ: {tied}.")
    lines += [
        "",
        "## WER",
        "",
        "Xếp theo bộ `vimd`. Dòng cuối là sản phẩm hiện tại, không xếp hạng.",
        "",
        *_table(
            ["Model", "Tham số", "`vimd`", "`fleurs`", "`noisy`", "`long`", "`ggroup`"],
            [
                [
                    f"**{names[i]}**" if i in ("before", "after") else names[i],
                    systems[i]["params"],
                    *(wer(s, i) for s in ("vimd", "fleurs", "noisy", "long", "ggroup")),
                ]
                for i in ranked
            ],
        ),
        "",
        "`vimd`: nói tự nhiên. `fleurs`: giọng đọc. `noisy`: micro xa, ồn, vang. `long`: file dài. "
        "`ggroup`: do nhóm làm ra Gipformer công bố, chỉ tham khảo.",
        "",
        "## So với Whisper large-v3-turbo",
        "",
        *_table(
            ["Model", "Số lỗi trên `vimd`", "Số lỗi trên `fleurs`"],
            [
                [names[i], *(change(data["versus_turbo"][s][i]) for s in ("vimd", "fleurs"))]
                for i in ranked
                if i != "before"
            ],
        ),
        "",
        "Trong ngoặc là khoảng tin cậy 95 %.",
        "",
        "## Tiêu chí phù hợp",
        "",
        *_table(
            [
                "Model",
                "RTF",
                "VRAM",
                "RAM",
                "Mốc từng từ",
                "Dấu câu so với bản gốc",
                "Chữ hoa",
                "WER nguyên văn",
                "Giấy phép",
                "Kết quả",
            ],
            [
                [
                    names[i],
                    f"{facts[i]['rtf']:.3f}",
                    f"{facts[i]['vram_mb']:.0f} MiB",
                    f"{facts[i]['rss_mb']:.0f} MB",
                    "có" if facts[i]["word_timestamps"] else "không",
                    f"{100 * facts[i]['marks_ratio']:.0f} %",
                    "có" if facts[i]["mixed_case"] else "không",
                    pct(facts[i]["wer_verbatim"]),
                    systems[i]["licence"],
                    verdict(facts[i]["failures"]),
                ]
                for i in ranked
            ],
        ),
        "",
        *(f"- **{code}**: {text}." for code, text in CRITERIA.items()),
        "",
        "RTF là thời gian xử lý chia thời lượng audio, càng thấp càng nhanh. Đo trên Kaggle, nên "
        "không phải tốc độ trên máy demo (GTX 1650 Ti). Gipformer và "
        "Zipformer chạy bằng CPU nên không chiếm VRAM. WER nguyên văn tính cả chữ hoa, dấu câu "
        "và chữ số trên bộ `fleurs`.",
        "",
        "## Chi tiết lỗi",
        "",
        *_table(
            ["Bộ", "Model", "Sai từ", "Thiếu từ", "Thừa từ", "CER", "WER không dấu", "Số chưa đọc"],
            [
                [
                    f"`{s}`",
                    names[i],
                    d["substitutions"],
                    d["deletions"],
                    d["insertions"],
                    pct(d["cer"]),
                    pct(d["wer_nodiac"]),
                    d["leftover_digit_tokens"],
                ]
                for s in MAIN_SUITES
                for i in ranked
                for d in (scores[s][i],)
            ],
        ),
        "",
        'Cột cuối là số token còn chữ số sau chuẩn hóa (như "5km"). Reference viết bằng chữ nên '
        "các token này bị tính là lỗi.",
        "",
    ]
    return "\n".join(lines)
