"""So sánh ghép cặp hai hệ thống trên cùng các clip, có khoảng tin cậy bootstrap.

WER là cấp corpus: tổng số lỗi chia tổng số từ, giống `wer/metrics.py`. Bootstrap lấy mẫu lại
theo cụm (`clusters`), không theo clip: các bản ồn của cùng một câu không phải là câu độc lập.
Mỗi lần lấy mẫu dùng cùng các cụm cho cả hai hệ thống, nên khoảng tin cậy là của hiệu số.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

DRAWS = 10_000
SEED = 2026
Interval = tuple[float, float]


@dataclass(frozen=True)
class Paired:
    """`points` và `relative` dương nghĩa là B ít lỗi hơn A."""

    rate_a: float
    rate_b: float
    points: float
    points_ci: Interval
    relative: float | None
    relative_ci: Interval | None
    better: int
    same: int
    worse: int
    clusters: int

    @property
    def significant(self) -> bool:
        """Khoảng tin cậy 95 % của hiệu số không chứa 0."""
        low, high = self.points_ci
        return low > 0 or high < 0


def _interval(values: np.ndarray) -> Interval:
    low, high = np.percentile(values, [2.5, 97.5])
    return float(low), float(high)


def paired(
    clusters: Sequence[str],
    ref: Sequence[float],
    errors_a: Sequence[float],
    errors_b: Sequence[float],
    draws: int = DRAWS,
    seed: int = SEED,
) -> Paired:
    """So lỗi của A và B; mỗi phần tử là một clip. Lỗi có thể là trung bình của nhiều lượt chạy."""
    if not ref or len({len(clusters), len(ref), len(errors_a), len(errors_b)}) != 1:
        raise ValueError("cần ít nhất một clip và các danh sách phải dài bằng nhau")
    names = sorted(set(clusters))
    index = np.array([names.index(c) for c in clusters])
    totals = np.zeros((len(names), 3))
    np.add.at(totals, index, np.column_stack([ref, errors_a, errors_b]).astype(float))

    rng = np.random.default_rng(seed)
    weights = rng.multinomial(len(names), np.full(len(names), 1 / len(names)), size=draws)
    words, a, b = (weights @ totals).T
    n, sum_a, sum_b = totals.sum(axis=0)
    relative = relative_ci = None
    if sum_a > 0:
        relative = float((sum_a - sum_b) / sum_a)
        kept = a > 0
        relative_ci = _interval((a[kept] - b[kept]) / a[kept])
    diff = np.asarray(errors_a, dtype=float) - np.asarray(errors_b, dtype=float)
    return Paired(
        rate_a=float(sum_a / n),
        rate_b=float(sum_b / n),
        points=float((sum_a - sum_b) / n),
        points_ci=_interval((a - b) / words),
        relative=relative,
        relative_ci=relative_ci,
        better=int((diff > 0).sum()),
        same=int((diff == 0).sum()),
        worse=int((diff < 0).sum()),
        clusters=len(names),
    )
