"""Cảnh báo của tiến trình stage (đổi model, chạy local) phải tới được log của worker."""

import json
import logging

import pytest

from meeting_pipeline import cli
from meeting_pipeline.runner import run_job
from meeting_pipeline.schemas import Stage

CANARY = "CANARY_TRANSCRIPT_31de"
SITECUSTOMIZE = """
import logging
from meeting_pipeline.stages import base

original = base.execute_stage

def execute_stage(stage, *args, **kwargs):
    if stage.value == "asr":
        logging.getLogger("meeting_pipeline.engines.remote").warning(
            "inference_fallback", extra={"event": "inference_fallback", "error_code": "TIMEOUT"}
        )
    return original(stage, *args, **kwargs)

base.execute_stage = execute_stage
"""


def test_stage_forwards_known_events_with_allowed_fields_only(workdir, monkeypatch, capsys):
    def stage(*_a, **_k):
        log = logging.getLogger("meeting_pipeline.engines.remote")
        log.warning(
            "inference_fallback",
            extra={"event": "inference_fallback", "error_code": "HTTP_503", "text": CANARY},
        )
        log.warning("khác", extra={"event": "something_else", "error_code": CANARY})
        log.warning(CANARY)
        raise RuntimeError

    monkeypatch.setattr(cli, "get_stage", lambda *_a, **_k: None)
    monkeypatch.setattr(cli, "execute_stage", stage)
    cli.run_stage(Stage.ASR, workdir, "fake")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines == [
        {
            "event": "notice",
            "stage": "asr",
            "name": "inference_fallback",
            "fields": {"error_code": "HTTP_503"},
        }
    ]


@pytest.mark.parametrize("resident", ["0", "1"])
def test_notice_of_a_real_stage_process_reaches_the_worker_log(
    job_spec, tmp_path, monkeypatch, caplog, resident
):
    """Engine trong subprocess ghi log; worker phải thấy lý do kèm job_id."""
    monkeypatch.setenv("PIPELINE_RESIDENT", resident)
    # Chèn một dòng log của engine vào stage asr trong subprocess (sitecustomize chạy đầu tiên).
    (tmp_path / "sitecustomize.py").write_text(SITECUSTOMIZE, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    caplog.set_level(logging.INFO, logger="meeting_pipeline.runner")
    run_job(job_spec, workdir=tmp_path / "wd", backend="fake")
    [record] = [r for r in caplog.records if getattr(r, "event", "") == "inference_fallback"]
    assert record.levelno == logging.WARNING
    assert (record.job_id, record.stage) == (job_spec.job_id, "asr")
    assert record.error_code == "TIMEOUT"
