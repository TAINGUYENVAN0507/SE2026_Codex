"""Hai lượt chạy độc lập trên Kaggle lệch nhau bao nhiêu (PROTOCOL.md, mục 8, dòng 14:50).

    cd evaluation
    uv run python benchmark/repeatability.py <output của notebook 4> results/2026-12-25

Lượt thứ hai là lượt thừa của notebook `04_do_do_chinh_xac_qwen`, không vào bảng kết quả nào. Ghi
`second_run.csv`: số lỗi từng clip của hai lượt, và chữ có giống hệt nhau không. Không ghi text.
"""

from __future__ import annotations

import csv
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import compare  # noqa: E402
import run_systems as runner  # noqa: E402

COLUMNS = ["suite", "system", "id", "ref", "first", "second", "same_text"]


def summary(rows: Iterable[Mapping]) -> list[dict[str, object]]:
    """WER của hai lượt và số clip đổi chữ, theo bộ và hệ thống."""
    groups: dict[tuple[str, str], list[Mapping]] = {}
    for row in rows:
        groups.setdefault((row["suite"], row["system"]), []).append(row)
    result = []
    for (suite, system), clips in groups.items():
        words = sum(int(c["ref"]) for c in clips)
        result.append(
            {
                "suite": suite,
                "system": system,
                "clips": len(clips),
                "changed": sum(not int(c["same_text"]) for c in clips),
                "first": sum(int(c["first"]) for c in clips) / words,
                "second": sum(int(c["second"]) for c in clips) / words,
            }
        )
    return result


def collect(folder: Path) -> list[dict[str, object]]:
    """So lượt 1 đã dùng để kết luận với lượt 1 trong `folder`."""
    result = []
    systems = runner.load_systems()
    for system, suite, repeat in runner.jobs(systems, runner.SUITES, list(systems)):
        used = runner.run_file(suite, system, repeat)
        root = folder / ("private" if suite in runner.PRIVATE_SUITES else "runs")
        spare = root / suite / system / used.name
        # Hai bản Qwen chỉ có một lượt: lượt đó đã nằm trong bảng kết quả.
        if repeat != 1 or systems[system]["engine"] == "llama":
            continue
        rows = runner.cm.read_manifest(
            runner.suites.manifest("vimd" if suite == "long" else suite)
        )[1]
        texts = [compare.read_run(path) for path in (used, spare)]
        scores = [compare.score_run(rows, runner.suites.DATASETS, path) for path in (used, spare)]
        for a, b in zip(*scores, strict=True):
            same = texts[0][a.id]["text"] == texts[1][a.id]["text"]
            values = (suite, system, a.id, a.ref, a.errors, b.errors, int(same))
            result.append(dict(zip(COLUMNS, values, strict=True)))
    return result


def main(argv: Sequence[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    rows = collect(Path(argv[0]))
    with (HERE / argv[1] / "second_run.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for s in summary(rows):
        print(
            f"{s['suite']:7} {s['system']:18} {s['changed']:3}/{s['clips']} clip đổi chữ, "
            f"{100 * s['first']:.2f} % và {100 * s['second']:.2f} %"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
