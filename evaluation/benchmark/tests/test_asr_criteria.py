import pytest
from asr_criteria import CRITERIA, Facts, check, recommend


def facts(**overrides) -> Facts:
    base = {
        "rtf": 0.1,
        "vram_mb": 1250.0,
        "failed": 0,
        "word_timestamps": True,
        "marks_ratio": 0.9,
        "mixed_case": True,
        "open_licence": True,
    }
    return Facts(**{**base, **overrides})


def test_a_system_that_meets_everything_has_no_failures():
    assert check(facts()) == []


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"failed": 1}, "K1"),
        ({"vram_mb": 4000.0}, "K1"),
        ({"rtf": 0.5}, "K2"),
        ({"word_timestamps": False}, "K3"),
        ({"marks_ratio": 0.2}, "K4"),
        ({"mixed_case": False}, "K4"),
        ({"open_licence": False}, "K5"),
    ],
)
def test_each_requirement_can_fail_alone(overrides, code):
    assert check(facts(**overrides)) == [code]


def test_every_code_is_explained():
    assert set(CRITERIA) == {"K1", "K2", "K3", "K4", "K5"}


def test_recommends_the_lowest_wer_among_those_that_qualify():
    failures = {"best": ["K3"], "mid": [], "worst": []}
    wer = {"best": 0.05, "mid": 0.08, "worst": 0.20}
    pick = recommend(failures, wer, tied=lambda a, b: False, rtf={"mid": 0.3, "worst": 0.1})
    assert (pick.system, pick.lowest_overall, pick.tied) == ("mid", "best", [])


def test_a_tie_goes_to_the_faster_system():
    failures = {"slow": [], "fast": [], "far": []}
    wer = {"slow": 0.080, "fast": 0.082, "far": 0.2}
    pick = recommend(
        failures,
        wer,
        tied=lambda a, b: "far" not in (a, b),
        rtf={"slow": 0.4, "fast": 0.1, "far": 0.05},
    )
    assert (pick.system, pick.tied) == ("fast", ["fast", "slow"])


def test_nothing_is_recommended_when_no_system_qualifies():
    pick = recommend({"a": ["K1"]}, {"a": 0.1}, tied=lambda a, b: False, rtf={"a": 1.0})
    assert pick.system is None
