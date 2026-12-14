import pytest

from scripts import release_checks


def test_selection(monkeypatch):
    seen = []
    monkeypatch.setattr(
        release_checks, "CASES", {"a": lambda: seen.append(1), "b": lambda: seen.append(2)}
    )
    release_checks.main(["--case", "b"])
    assert seen == [2]
    release_checks.main([])
    assert seen == [2, 1, 2]
    with pytest.raises(SystemExit) as exc:
        release_checks.main(["--case", "a", "--case", "missing"])
    assert exc.value.code != 0 and seen == [2, 1, 2]


def test_failure_propagates(monkeypatch):
    def fail():
        raise AssertionError("Lỗi nghiệm thu")

    monkeypatch.setattr(
        release_checks, "CASES", {"a": fail, "b": lambda: pytest.fail("Đã chạy tiếp")}
    )
    with pytest.raises(AssertionError, match="Lỗi nghiệm thu"):
        release_checks.main([])
