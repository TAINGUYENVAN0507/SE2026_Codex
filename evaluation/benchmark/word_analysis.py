"""Ghép Gipformer sửa được từ nào, làm hỏng từ nào (BAO_CAO.md, mục 7).

    cd evaluation && uv run python benchmark/word_analysis.py results/2026-12-25

Ghi `words.json` cạnh `summary.json`. Phân tích này làm thêm sau khi xem kết quả, không nằm trong
luật kết luận của PROTOCOL.md. Với `vimd` (không phân phối lại) chỉ ghi số đếm và các từ đơn hay
bị thừa, không ghi cặp từ hay câu nào.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import jiwer

HERE = Path(__file__).resolve().parent
for _path in (HERE, HERE.parent / "normalizer"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import asr_suites as suites  # noqa: E402
import run_systems as runner  # noqa: E402
from vi_normalize import normalize  # noqa: E402

BEFORE, SECOND, AFTER = "before", "gipformer", "after"
SUITES = ("fleurs", "noisy", "vimd")
# Ba họ model khác nguồn gốc. PhoWhisper huấn luyện tiếp từ Whisper nên cùng một họ.
FAMILIES = {
    "gipformer": ("gipformer", "after"),
    "whisper": ("before", "whisper-large-v3", "phowhisper-large"),
    "qwen": ("qwen3-asr-1.7b",),
}
FAMILY = {system: family for family, systems in FAMILIES.items() for system in systems}
# Hai bản căn có thể đặt cùng một từ thừa lệch nhau vài vị trí.
NEAR = 2
TOP = 20


@dataclass(frozen=True)
class Aligned:
    correct: tuple[bool, ...]
    """Từng từ của transcript gốc có được nghe đúng không."""
    heard: tuple[str, ...]
    """Từ model viết ở chỗ đó, rỗng là bỏ sót."""
    extra: tuple[tuple[int, str], ...]
    """Từ model viết thừa: (đứng trước từ gốc thứ mấy, từ)."""


def align(reference: str, hypothesis: str) -> Aligned:
    ref, hyp = reference.split(), hypothesis.split()
    if not hyp:
        return Aligned((False,) * len(ref), ("",) * len(ref), ())
    correct, heard = [False] * len(ref), [""] * len(ref)
    extra: list[tuple[int, str]] = []
    for chunk in jiwer.process_words(reference, hypothesis).alignments[0]:
        words = hyp[chunk.hyp_start_idx : chunk.hyp_end_idx]
        if chunk.type == "insert":
            extra += [(chunk.ref_start_idx, word) for word in words]
            continue
        for n, i in enumerate(range(chunk.ref_start_idx, chunk.ref_end_idx)):
            correct[i] = chunk.type == "equal"
            heard[i] = words[n] if chunk.type != "delete" else ""
    return Aligned(tuple(correct), tuple(heard), tuple(extra))


@dataclass(frozen=True)
class Clip:
    """Bốn bản chữ của một clip, đã chuẩn hóa."""

    reference: str
    before: str
    second: str
    after: str


def fusion_effect(clips: Iterable[Clip]) -> dict[str, object]:
    """Trên từng từ của transcript gốc: Whisper, Gipformer và bản ghép, ai đúng ai sai."""
    count: Counter = Counter()
    repaired: Counter = Counter()
    damaged: Counter = Counter()
    for clip in clips:
        words = clip.reference.split()
        w, g, f = (align(clip.reference, h) for h in (clip.before, clip.second, clip.after))
        for i, word in enumerate(words):
            count[w.correct[i], g.correct[i], f.correct[i]] += 1
            if f.correct[i] and not w.correct[i]:
                repaired[w.heard[i], word] += 1
            elif w.correct[i] and not f.correct[i]:
                damaged[word, f.heard[i]] += 1

    def total(whisper: bool, fused: bool) -> int:
        return sum(count[whisper, g, fused] for g in (True, False))

    def only(whisper: bool) -> dict[str, int]:
        right, wrong = count[whisper, not whisper, True], count[whisper, not whisper, False]
        return {"words": right + wrong, "kept_right": right}

    return {
        "words": count.total(),
        "both_right": total(True, True),
        "repaired": total(False, True),
        "damaged": total(True, False),
        "both_wrong": total(False, False),
        "only_second_right": only(False),
        "only_whisper_right": only(True),
        "repaired_pairs": [[*pair, n] for pair, n in repaired.most_common(TOP)],
        "damaged_pairs": [[*pair, n] for pair, n in damaged.most_common(TOP)],
    }


def shared_extras(clips: Iterable[tuple[str, Mapping[str, str]]], system: str) -> dict[str, object]:
    """Từ thừa của `system` mà model thuộc họ khác cũng nghe ở gần đúng chỗ đó."""
    extra = one = both = 0
    common: Counter = Counter()
    others = [family for family in FAMILIES if family != FAMILY[system]]
    for reference, hyps in clips:
        found = {name: align(reference, text).extra for name, text in hyps.items()}
        for place, word in found[system]:
            agree = sum(
                any(
                    word == other and abs(place - at) <= NEAR
                    for name, extras in found.items()
                    if FAMILY[name] == family
                    for at, other in extras
                )
                for family in others
            )
            extra += 1
            one += agree >= 1
            both += agree == len(others)
            if agree:
                common[word] += 1
    return {
        "extra": extra,
        "one_family": one,
        "both_families": both,
        "common": [[word, n] for word, n in common.most_common(TOP // 2)],
    }


def _texts(suite: str, system: str) -> dict[str, str]:
    lines = runner.run_file(suite, system, 1).read_text(encoding="utf-8").splitlines()
    return {item["id"]: normalize(item["text"]) for item in map(json.loads, lines)}


def _references(suite: str) -> dict[str, str]:
    _, rows = suites.cm.read_manifest(suites.manifest(suite))
    return {
        r["id"]: normalize((suites.DATASETS / r["ref_path"]).read_text(encoding="utf-8"))
        for r in rows
    }


def analyse(suite: str) -> dict[str, object]:
    refs = _references(suite)
    before, second, after = (_texts(suite, s) for s in (BEFORE, SECOND, AFTER))
    effect = fusion_effect(Clip(refs[i], before[i], second[i], after[i]) for i in refs)
    if suite not in runner.PRIVATE_SUITES:
        return effect
    public = {k: v for k, v in effect.items() if not k.endswith("_pairs")}
    texts = {system: _texts(suite, system) for system in FAMILY}
    rows = [(refs[i], {system: t[i] for system, t in texts.items()}) for i in refs]
    return {**public, "extras": {system: shared_extras(rows, system) for system in FAMILY}}


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    out = HERE / argv[0] / "words.json"
    result = {suite: analyse(suite) for suite in SUITES}
    text = json.dumps(result, ensure_ascii=False, indent=1)
    out.write_text(text + "\n", encoding="utf-8")
    print(f"đã ghi {argv[0]}/{out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
