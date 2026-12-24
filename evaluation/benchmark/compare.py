"""Chấm mọi lượt chạy của benchmark ASR và sinh hai báo cáo (PROTOCOL.md).

    cd evaluation && uv run python benchmark/compare.py

Ghi vào `benchmark/results/<ngày>/`:

- `before_after.md`: trước và sau khi ghép Gipformer.
- `models.md`: so các model mã nguồn mở, tiêu chí phù hợp, kết luận theo luật đã chốt.
- `summary.json`, `per_sample.csv`: mọi con số trong hai báo cáo, tính lại được.
- `env.json`: git SHA, model, phiên bản, phần cứng của từng lượt chạy.

Không file nào chứa text của transcript.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL_ROOT = HERE.parent
for _sub in ("normalizer", "datasets", "wer", "performance"):
    if str(EVAL_ROOT / _sub) not in sys.path:
        sys.path.insert(0, str(EVAL_ROOT / _sub))

import asr_report as report  # noqa: E402
import asr_suites as suites  # noqa: E402
import check_manifest as cm  # noqa: E402
import run_systems as runner  # noqa: E402
from asr_criteria import Facts, check, recommend  # noqa: E402
from asr_stats import Paired, paired  # noqa: E402
from asr_text import leftover_digits, marks_per_100_words, verbatim_errors  # noqa: E402
from metrics import score  # noqa: E402
from run_wer import normalizer_fingerprint, sha256_file  # noqa: E402

RESULTS = HERE / "results"
MAIN_SUITES = ("fleurs", "vimd")
BEFORE, AFTER = "before", "after"


class InputError(Exception):
    """Thiếu dữ liệu: dừng, không ghi báo cáo nào."""


@dataclass(frozen=True)
class ClipScore:
    id: str
    ref: int
    substitutions: int
    deletions: int
    insertions: int
    chars: int
    char_errors: int
    nodiac_errors: int
    leftover: int
    failed: bool

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions


def read_run(path: Path) -> dict[str, dict]:
    if not path.exists():
        raise InputError(f"chưa có {path.name} của {path.parent.name} trên bộ {path.parts[-3]}")
    lines = path.read_text(encoding="utf-8").splitlines()
    return {item["id"]: item for item in map(json.loads, lines)}


def score_run(rows: Sequence[dict], base: Path, path: Path) -> list[ClipScore]:
    hyps = read_run(path)
    missing = [r["id"] for r in rows if r["id"] not in hyps]
    if missing:
        raise InputError(f"{path.parent.name}/{path.name}: thiếu {len(missing)} clip")
    result = []
    for row in rows:
        hyp = hyps[row["id"]]
        s = score((base / row["ref_path"]).read_text(encoding="utf-8"), hyp["text"])
        result.append(
            ClipScore(
                id=row["id"],
                ref=s.words.ref_len,
                substitutions=s.words.substitutions,
                deletions=s.words.deletions,
                insertions=s.words.insertions,
                chars=s.chars.ref_len,
                char_errors=s.chars.errors,
                nodiac_errors=s.words_nodiac.errors,
                leftover=leftover_digits(hyp["text"]),
                failed=bool(hyp.get("error")),
            )
        )
    return result


def mean_errors(runs: Sequence[Sequence[ClipScore]]) -> dict[str, float]:
    """Số lỗi trung bình của từng clip qua các lượt chạy."""
    return {
        clips[0].id: sum(c.errors for c in clips) / len(clips) for clips in zip(*runs, strict=True)
    }


def cluster(clip_id: str) -> str:
    return clip_id.split("--")[0]


def groups(row: Mapping[str, str]) -> dict[str, str]:
    pairs = (part.split("=", 1) for part in row["notes"].split(";") if "=" in part)
    found = dict(pairs)
    if row["condition"]:
        found["condition"] = row["condition"]
    return found


def totals(run: Iterable[ClipScore]) -> dict[str, object]:
    run = list(run)
    ref, chars = sum(c.ref for c in run), sum(c.chars for c in run)
    return {
        "clips": len(run),
        "failed": sum(c.failed for c in run),
        "ref_tokens": ref,
        "wer": sum(c.errors for c in run) / ref,
        "cer": sum(c.char_errors for c in run) / chars,
        "wer_nodiac": sum(c.nodiac_errors for c in run) / ref,
        "substitutions": sum(c.substitutions for c in run),
        "deletions": sum(c.deletions for c in run),
        "insertions": sum(c.insertions for c in run),
        "leftover_digit_tokens": sum(c.leftover for c in run),
    }


def per_sample_rows(
    suite: str, system: str, repeat: int, run: Iterable[ClipScore]
) -> list[dict[str, object]]:
    return [
        {"suite": suite, "system": system, "repeat": repeat, **asdict(c), "failed": int(c.failed)}
        for c in run
    ]


def compare(
    a: Sequence[Sequence[ClipScore]],
    b: Sequence[Sequence[ClipScore]],
    keep: Callable[[str], bool] = lambda _id: True,
) -> Paired:
    """So hai hệ thống trên cùng các clip; mỗi bên là danh sách các lượt chạy."""
    errors_a, errors_b = mean_errors(a), mean_errors(b)
    ref = {c.id: c.ref for c in a[0] if keep(c.id)}
    return paired(
        [cluster(i) for i in ref],
        list(ref.values()),
        [errors_a[i] for i in ref],
        [errors_b[i] for i in ref],
    )


def best_wer(
    ranks: Mapping[str, Sequence[str]], clear: Callable[[str, str, str], bool]
) -> str | None:
    """Model đứng đầu mọi bộ chính và hơn rõ ràng model đứng thứ hai; không có thì None."""
    winners = {order[0] for order in ranks.values()}
    if len(winners) != 1:
        return None
    if all(clear(suite, order[0], order[1]) for suite, order in ranks.items()):
        return winners.pop()
    return None


# ------------------------------------------------------------------ toàn bộ benchmark


class Benchmark:
    """Đọc và chấm các lượt chạy, mỗi lượt chỉ chấm một lần."""

    def __init__(self, systems: dict[str, dict]) -> None:
        self.systems = systems
        self.score = cache(self._score)

    @cache  # noqa: B019  # một đối tượng cho cả lần chạy
    def rows(self, suite: str) -> list[dict]:
        source = "vimd" if suite == "long" else suite
        return cm.read_manifest(suites.manifest(source))[1]

    def _score(self, suite: str, system: str, repeat: int = 1) -> list[ClipScore]:
        path = runner.run_file(suite, system, repeat)
        return score_run(self.rows(suite), suites.DATASETS, path)

    def repeats(self, suite: str, system: str) -> list[list[ClipScore]]:
        planned = runner.jobs(self.systems, [suite], [system])
        return [self.score(suite, system, repeat) for _, _, repeat in planned]

    def texts(self, suite: str, system: str) -> list[str]:
        hyps = read_run(runner.run_file(suite, system, 1))
        return [hyps[r["id"]]["text"] for r in self.rows(suite)]

    def references(self, suite: str) -> list[str]:
        return [
            (suites.DATASETS / r["ref_path"]).read_text(encoding="utf-8").strip()
            for r in self.rows(suite)
        ]


def before_after(bench: Benchmark) -> dict[str, dict]:
    result = {}
    for suite in runner.SUITES:
        a, b = bench.repeats(suite, BEFORE), bench.repeats(suite, AFTER)
        by_group: dict[str, dict] = {}
        labels = {r["id"]: groups(r) for r in bench.rows(suite)}
        for key in ("region", "gender", "condition", "domain"):
            for value in sorted({g[key] for g in labels.values() if key in g}):
                members = {i for i, g in labels.items() if g.get(key) == value}
                by_group[f"{key}={value}"] = {
                    "clips": len(members),
                    **asdict(compare(a, b, members.__contains__)),
                }
        merged = [read_run(runner.run_file(suite, AFTER, n + 1)) for n in range(len(b))]
        result[suite] = {
            **asdict(compare(a, b)),
            "clips": len(a[0]),
            "ref_tokens": sum(c.ref for c in a[0]),
            "runs_before": [totals(run) for run in a],
            "runs_after": [totals(run) for run in b],
            "groups": by_group,
            # Gipformer lỗi thì sản phẩm lùi về riêng Whisper; số clip như vậy phải là 0.
            "fallbacks": sum("+" not in h["engine"] for run in merged for h in run.values()),
        }
    return result


def model_facts(bench: Benchmark) -> tuple[dict[str, dict], dict[str, list[str]]]:
    ref_marks = marks_per_100_words(bench.references("fleurs"))
    facts, failures = {}, {}
    for system, spec in bench.systems.items():
        path = runner.RUNS / "speed" / f"{system}.json"
        if not path.exists():
            raise InputError(f"chưa đo tốc độ của {system}")
        speed = json.loads(path.read_text(encoding="utf-8"))["speed"]
        texts = bench.texts("fleurs", system)
        pairs = [
            verbatim_errors(r, h) for r, h in zip(bench.references("fleurs"), texts, strict=True)
        ]
        failed = sum(c.failed for s in MAIN_SUITES for c in bench.score(s, system, 1))
        joined = "".join(texts)
        fact = Facts(
            rtf=speed["rtf"],
            vram_mb=speed["peak_vram_mb"],
            failed=failed + len(speed["errors"]),
            word_timestamps=spec["word_timestamps"],
            marks_ratio=marks_per_100_words(texts) / ref_marks,
            mixed_case=joined != joined.lower() and joined != joined.upper(),
            open_licence=spec["open_licence"],
        )
        failures[system] = check(fact)
        facts[system] = {
            **asdict(fact),
            "rss_mb": speed["peak_rss_mb"],
            "wer_verbatim": sum(e for e, _ in pairs) / sum(n for _, n in pairs),
            "failures": failures[system],
        }
    return facts, failures


def models(bench: Benchmark) -> dict[str, object]:
    ids = [s for s in bench.systems if s != AFTER]
    scores = {
        suite: {
            system: totals(bench.score(suite, system, 1))
            for system, _, _ in runner.jobs(bench.systems, [suite], list(bench.systems))
        }
        for suite in runner.SUITES
    }

    def pair(suite: str, a: str, b: str) -> Paired:
        return compare([bench.score(suite, a, 1)], [bench.score(suite, b, 1)])

    ranks = {s: sorted(ids, key=lambda i, s=s: scores[s][i]["wer"]) for s in MAIN_SUITES}
    facts, failures = model_facts(bench)
    pick = recommend(
        {i: failures[i] for i in ids},
        {i: scores["vimd"][i]["wer"] for i in ids},
        tied=lambda a, b: not pair("vimd", a, b).significant,
        rtf={i: facts[i]["rtf"] for i in ids},
    )
    return {
        "scores": scores,
        "ranks": ranks,
        "facts": facts,
        # Dương: hệ thống đó ít lỗi hơn Whisper turbo.
        "versus_turbo": {
            s: {i: asdict(pair(s, BEFORE, i)) for i in bench.systems if i != BEFORE}
            for s in MAIN_SUITES
        },
        "best_wer": best_wer(ranks, lambda s, a, b: pair(s, a, b).significant),
        "pick": asdict(pick),
    }


def environment() -> dict[str, object]:
    metas = sorted((runner.RUNS / "meta").glob("*.json"))
    speeds = sorted((runner.RUNS / "speed").glob("*.json"))
    return {
        "normalizer_sha256": normalizer_fingerprint(),
        "manifests": {s: sha256_file(suites.manifest(s)) for s in runner.SUITES if s != "long"},
        "quality_runs": {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in metas},
        "speed_runs": {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in speeds},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args(argv)
    bench = Benchmark(runner.load_systems())
    try:
        summary = {"before_after": before_after(bench), "models": models(bench)}
        lines = [
            line
            for system, suite, repeat in runner.jobs(bench.systems, runner.SUITES, bench.systems)
            for line in per_sample_rows(suite, system, repeat, bench.score(suite, system, repeat))
        ]
        env = environment()
    except InputError as e:
        print(e, file=sys.stderr)
        return 1

    out = RESULTS / args.date.isoformat()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "per_sample.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(lines[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(lines)
    runner._write_json(out / "summary.json", summary)
    runner._write_json(out / "env.json", env)
    (out / "before_after.md").write_text(
        report.before_after(summary["before_after"], summary["models"]["facts"]), encoding="utf-8"
    )
    (out / "models.md").write_text(
        report.models(summary["models"], bench.systems), encoding="utf-8"
    )
    print(f"đã ghi {out.relative_to(EVAL_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
