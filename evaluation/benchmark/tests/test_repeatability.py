import repeatability as r


def test_summary_of_two_runs():
    rows = [
        {"suite": "vimd", "system": "a", "ref": 10, "first": 1, "second": 1, "same_text": 1},
        {"suite": "vimd", "system": "a", "ref": 10, "first": 2, "second": 3, "same_text": 0},
        {"suite": "vimd", "system": "b", "ref": 20, "first": 5, "second": 5, "same_text": 1},
    ]
    assert r.summary(rows) == [
        {"suite": "vimd", "system": "a", "clips": 2, "changed": 1, "first": 0.15, "second": 0.2},
        {"suite": "vimd", "system": "b", "clips": 1, "changed": 0, "first": 0.25, "second": 0.25},
    ]
