"""Dựng bốn notebook của benchmark từ đúng script và log đã chạy trên Kaggle.

    cd evaluation && uv run python benchmark/build_notebooks.py

Trên Kaggle, mỗi lượt là một notebook kiểu "script": Kaggle nhận `kaggle_run.py`, bọc thành
`__script__.ipynb` một ô rồi chạy. Ở đây script được cắt thành nhiều ô cho dễ đọc, và log thật
được gắn làm kết quả của ô cuối. Ghép các ô lại là đúng script cũ, từng ký tự (có test). Nguồn
nằm trong `notebooks/kaggle/<tên>/`: `kaggle_run.py`, `kernel-metadata.json`, `run.log`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
NOTEBOOKS = HERE / "notebooks"
KAGGLE = NOTEBOOKS / "kaggle"
CELL_START = re.compile(r"^(# -{10,}|def |if __name__)")
PROGRESS = re.compile(r"\d+%\|")


@dataclass(frozen=True)
class Run:
    file: str
    folder: str
    title: str
    about: str


RUNS = (
    Run(
        "01_dung_du_lieu.ipynb",
        "data",
        "Notebook 1: dựng dữ liệu",
        "Tải FLEURS, ViMD, G-Group đúng phiên bản ghim, chọn clip theo seed, tạo bộ ồn, bộ file "
        "dài và file đo tốc độ. Script dừng nếu danh sách clip hoặc sha256 khác bản đã commit "
        "trong repo.\n\nKết quả: 187 + 126 + 90 + 200 clip, 5 file dài và 1 file đo tốc độ, dùng "
        "chung cho ba notebook sau. Lượt này chạy không GPU.",
    ),
    Run(
        "02_do_toc_do.ipynb",
        "speed",
        "Notebook 2: đo tốc độ, VRAM, RAM của 12 hệ thống",
        "Từng hệ thống chạy một mình trên một GPU Tesla T4, 3 lần trên cùng một file 189 giây, "
        "lấy trung vị. Máy không làm việc gì khác.\n\nKết quả: 12/12 hệ thống chạy xong, không "
        "lỗi. Mỗi dòng `rtf` trong log là một hệ thống. Bản đã xử lý: "
        "[`runs/speed/`](../runs/speed/).",
    ),
    Run(
        "03_do_do_chinh_xac.ipynb",
        "wer",
        "Notebook 3: đo độ chính xác",
        "Hai GPU Tesla T4 chạy song song, mỗi GPU một làn. Riêng cấu hình trước và sau khi ghép "
        "chạy 3 lượt trên hai bộ chính.\n\nKết quả: 10 hệ thống chạy xong, 58 lượt, 8542 clip, "
        "không clip nào lỗi. **Hai bản Qwen3-ASR hỏng ngay từ đầu** (hai `Traceback` ở phút thứ "
        "3): code ghi đè đường dẫn thư viện nên llama.cpp không thấy GPU. Vì vậy Kaggle ghi "
        "trạng thái lượt này là lỗi. Qwen được đo bù ở notebook 4; mười hệ thống kia không bị "
        "ảnh hưởng vì mỗi hệ thống là một tiến trình riêng.",
    ),
    Run(
        "04_do_do_chinh_xac_qwen.ipynb",
        "wer-qwen",
        "Notebook 4: đo bù hai bản Qwen3-ASR",
        "Chạy lại với bản sửa. Dự định chỉ chạy hai bản Qwen, nhưng `ONLY` không được chuyển cho "
        "tiến trình của từng GPU nên cả 12 hệ thống cùng chạy.\n\nKết quả: 66 lượt, 9748 clip, "
        "không clip nào lỗi. Bảng kết quả chỉ lấy hai bản Qwen từ đây, đúng như đã ghi trong "
        "[`PROTOCOL.md`](../PROTOCOL.md) trước khi chấm. Lượt thừa của mười hệ thống còn lại "
        "được dùng để kiểm độ lặp lại: "
        "[`second_run.csv`](../results/2026-12-25/second_run.csv).",
    ),
)


def split_script(source: str) -> list[str]:
    """Cắt ở docstring, tiêu đề mục, hàm và khối chính. Nối lại là đúng `source`."""
    end = source.index('"""\n', 3) + len('"""\n')
    end = len(source) - len(source[end:].lstrip("\n"))
    cells = [source[:end], ""]
    for line in source[end:].splitlines(keepends=True):
        only_banner = all(x.startswith("#") or not x.strip() for x in cells[-1].splitlines())
        if CELL_START.match(line) and not (only_banner and "#" in cells[-1]):
            cells.append("")
        cells[-1] += line
    return cells


def log_outputs(log: Sequence[Mapping]) -> tuple[list[dict], int]:
    """Log của Kaggle thành output của notebook, bỏ các dòng thanh tiến độ tải model."""
    outputs: list[dict] = []
    dropped = 0
    for part in log:
        lines = part["data"].splitlines(keepends=True)
        kept = [line for line in lines if not PROGRESS.search(line)]
        dropped += len(lines) - len(kept)
        if not "".join(kept).strip():
            continue
        if not outputs or outputs[-1]["name"] != part["stream_name"]:
            outputs.append({"name": part["stream_name"], "output_type": "stream", "text": []})
        outputs[-1]["text"] += kept
    return outputs, dropped


def _intro(run: Run, seconds: float, dropped: int, metadata: Mapping) -> str:
    source = f"kaggle/{run.folder}"
    hardware = "2 x Tesla T4" if metadata["enable_gpu"] else "CPU"
    note = f", đã bỏ {dropped} dòng thanh tiến độ" if dropped else ""
    return (
        f"# {run.title}\n\n{run.about}\n\n"
        f"| | |\n|---|---|\n"
        f"| Chạy lúc | 25/12/2026, trên Kaggle ({hardware}) |\n"
        f"| Thời gian chạy | {seconds / 60:.0f} phút |\n"
        f"| Tên trên Kaggle | `{metadata['title']}` (riêng tư, vì chứa audio ViMD và G-Group) |\n"
        f"| Script gốc | [`{source}/kaggle_run.py`]({source}/kaggle_run.py) |\n"
        f"| Log gốc | [`{source}/run.log`]({source}/run.log) |\n\n"
        "**Notebook này được dựng từ script và log ở trên** (`build_notebooks.py`), không chạy "
        f"lại: code là nguyên văn, chỉ cắt thành nhiều ô; log thật nằm ở ô cuối{note}. "
        "Cách chạy lại: [README](README.md)."
    )


def build(run: Run) -> dict:
    folder = KAGGLE / run.folder
    metadata = json.loads((folder / "kernel-metadata.json").read_text(encoding="utf-8"))
    log = json.loads((folder / "run.log").read_text(encoding="utf-8"))
    outputs, dropped = log_outputs(log)
    cells: list[dict] = [
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": text.splitlines(keepends=True),
        }
        for text in split_script((folder / "kaggle_run.py").read_text(encoding="utf-8"))
    ]
    cells[-1].update(outputs=outputs, execution_count=1)
    intro = _intro(run, log[-1]["time"], dropped, metadata)
    title = {"cell_type": "markdown", "metadata": {}, "source": intro.splitlines(keepends=True)}
    kernel = {"display_name": "Python 3", "language": "python", "name": "python3"}
    return {
        "cells": [title, *cells],
        "metadata": {"kernelspec": kernel, "language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 4,
    }


def main() -> int:
    for run in RUNS:
        text = json.dumps(build(run), ensure_ascii=False, indent=1)
        (NOTEBOOKS / run.file).write_text(text + "\n", encoding="utf-8")
        print(f"đã ghi notebooks/{run.file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
