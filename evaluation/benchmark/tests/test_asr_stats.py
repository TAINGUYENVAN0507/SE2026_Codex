import pytest
from asr_stats import paired


def test_relative_reduction_uses_corpus_error_rates():
    # Câu dài nặng hơn câu ngắn: 10 + 2 lỗi trên 100 + 10 từ, không lấy trung bình WER từng câu.
    p = paired(["a", "b"], [100, 10], [10, 2], [5, 1], draws=200)
    assert p.rate_a == pytest.approx(12 / 110)
    assert p.rate_b == pytest.approx(6 / 110)
    assert p.points == pytest.approx(6 / 110)
    assert p.relative == pytest.approx(0.5)


def test_interval_holds_the_estimate_and_is_reproducible():
    clusters = [f"c{i}" for i in range(40)]
    a = [3 + i % 4 for i in range(40)]
    b = [2 + i % 3 for i in range(40)]
    p = paired(clusters, [20] * 40, a, b, draws=2000, seed=7)
    assert p.points_ci[0] < p.points < p.points_ci[1]
    assert p.relative_ci[0] < p.relative < p.relative_ci[1]
    assert p == paired(clusters, [20] * 40, a, b, draws=2000, seed=7)


def test_same_errors_give_a_zero_interval():
    p = paired(["a", "b", "c"], [10, 10, 10], [1, 2, 3], [1, 2, 3], draws=100)
    assert (p.points, p.points_ci) == (0, (0, 0))
    assert not p.significant


def test_clips_of_one_cluster_are_resampled_together():
    # Mười bản ồn của cùng một câu không được coi là mười câu độc lập.
    a, b = [5, 0] * 10, [0, 1] * 10
    ref = [10] * 20
    together = paired(["x", "y"] * 10, ref, a, b, draws=2000)
    alone = paired([f"c{i}" for i in range(20)], ref, a, b, draws=2000)

    def width(p):
        return p.points_ci[1] - p.points_ci[0]

    assert width(together) > 2 * width(alone)


def test_counts_clips_better_same_and_worse():
    p = paired(["a", "b", "c", "d"], [10] * 4, [3, 2, 1, 1], [1, 1, 1, 2], draws=50)
    assert (p.better, p.same, p.worse) == (2, 1, 1)


def test_significant_only_when_the_interval_excludes_zero():
    n = 60
    clusters = [str(i) for i in range(n)]
    clear = paired(clusters, [10] * n, [4] * n, [2] * n, draws=500)
    noise = paired(clusters, [10] * n, [2, 3] * 30, [3, 2] * 30, draws=500)
    assert clear.significant
    assert not noise.significant


def test_rejects_uneven_or_empty_input():
    with pytest.raises(ValueError):
        paired(["a"], [10, 10], [1], [1])
    with pytest.raises(ValueError):
        paired([], [], [], [])


def test_no_errors_before_has_no_relative_reduction():
    p = paired(["a", "b"], [10, 10], [0, 0], [0, 1], draws=50)
    assert p.relative is None
    assert p.relative_ci is None
