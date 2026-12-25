import json

import build_notebooks as b
import pytest

SCRIPT = '''"""Mô tả."""

import os

MODE = "speed"


# ------------------------------------------------------------------ trên Kaggle


def run():
    return MODE


if __name__ == "__main__":
    run()
'''


def test_cells_put_together_are_the_original_script():
    cells = b.split_script(SCRIPT)
    assert "".join(cells) == SCRIPT
    assert cells[0].startswith('"""Mô tả."""')
    assert cells[-1].startswith("if __name__")
    assert len(cells) == 4


def test_log_drops_progress_bars_and_says_how_many():
    bar = "tải:  10%|#   | 1/10 [00:01<00:09, 1.0it/s]"
    log = [
        {"stream_name": "stdout", "time": 1.0, "data": "bắt đầu\n"},
        {"stream_name": "stderr", "time": 2.0, "data": bar},
        {"stream_name": "stdout", "time": 3.0, "data": "xong\n"},
    ]
    outputs, dropped = b.log_outputs(log)
    assert dropped == 1
    assert [o["name"] for o in outputs] == ["stdout"]
    assert "".join(outputs[0]["text"]) == "bắt đầu\nxong\n"


@pytest.mark.parametrize("run", b.RUNS, ids=lambda run: run.file)
def test_committed_notebook_matches_the_script_that_ran(run):
    """Notebook trong repo phải đúng là script và log của Kaggle, không sửa tay."""
    committed = json.loads((b.NOTEBOOKS / run.file).read_text(encoding="utf-8"))
    assert committed == b.build(run)
    code = ["".join(c["source"]) for c in committed["cells"] if c["cell_type"] == "code"]
    script = (b.KAGGLE / run.folder / "kaggle_run.py").read_text(encoding="utf-8")
    assert "".join(code) == script
