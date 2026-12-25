import asr_report as r


def result(**overrides) -> dict:
    base = {
        "rate_a": 0.10,
        "rate_b": 0.06,
        "points": 0.04,
        "points_ci": (0.03, 0.05),
        "relative": 0.4,
        "relative_ci": (0.31, 0.48),
        "better": 60,
        "same": 30,
        "worse": 10,
        "clusters": 100,
    }
    return {**base, **overrides}


def test_a_clear_reduction_is_stated_with_its_interval():
    assert r.change(result()) == "giảm 40.0 % (31.0 đến 48.0 %)"


def test_an_increase_is_called_an_increase():
    text = r.change(
        result(points=-0.02, points_ci=(-0.03, -0.01), relative=-0.2, relative_ci=(-0.3, -0.1))
    )
    assert text == "tăng 20.0 % (10.0 đến 30.0 %)"


def test_an_unclear_difference_is_not_called_a_reduction():
    text = r.change(result(points_ci=(-0.01, 0.05), relative=0.1, relative_ci=(-0.05, 0.2)))
    assert text == "chưa rõ khác biệt (giảm 10.0 %, khoảng -5.0 đến 20.0 %)"


def test_no_error_before_has_no_percentage():
    assert r.change(result(points=0, points_ci=(0, 0), relative=None, relative_ci=None)) == "—"


def test_failures_are_listed_or_marked_as_passed():
    assert r.verdict([]) == "Đạt"
    assert r.verdict(["K3", "K5"]) == "Không đạt K3, K5"
