"""Host thường trú (`serve-stages`): một process chạy nhiều stage, giữ model giữa các job."""

import os
import signal
import sys
import time

import pytest

from meeting_pipeline import runner, stage_host
from meeting_pipeline.errors import (
    ErrorCode,
    PermanentPipelineError,
    StageTimeoutError,
    TransientPipelineError,
)
from meeting_pipeline.runner import StageTimeout, TimeoutPolicy, run_job
from meeting_pipeline.schemas import Stage


@pytest.fixture(autouse=True)
def resident(monkeypatch):
    monkeypatch.setenv("PIPELINE_RESIDENT", "1")


def run(spec, wd, scenario="ok", **kw):
    return run_job(spec, workdir=wd, backend="fake", env={"FAKE_SCENARIO": scenario}, **kw)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # Zombie chưa được wait vẫn "tồn tại": coi là chết nếu /proc báo trạng thái Z.
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(")")[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


def test_host_is_reused_across_stages_and_jobs(job_spec, tmp_path):
    outcome = run(job_spec, tmp_path / "a")
    assert set(outcome.stage_status.values()) == {"succeeded"}
    pid = stage_host.current_host().pid
    run(job_spec, tmp_path / "b")
    assert stage_host.current_host().pid == pid


def test_timeout_kills_host_and_next_job_gets_a_new_one(job_spec, tmp_path):
    run(job_spec, tmp_path / "warm")
    old = stage_host.current_host().pid
    policy = TimeoutPolicy(
        stages={**TimeoutPolicy().stages, Stage.ASR: StageTimeout(base_sec=1.5, per_audio_sec=0)}
    )
    with pytest.raises(StageTimeoutError):
        run(job_spec, tmp_path / "t", "timeout", timeouts=policy)
    assert stage_host.current_host() is None
    assert not alive(old)
    run(job_spec, tmp_path / "after")
    assert stage_host.current_host().pid != old


def test_host_restarts_when_env_changes(job_spec, tmp_path):
    run(job_spec, tmp_path / "a")
    old = stage_host.current_host().pid
    run_job(job_spec, workdir=tmp_path / "b", backend="fake", env={"FAKE_SCENARIO": "ok", "X": "1"})
    assert stage_host.current_host().pid != old
    assert not alive(old)


def test_dead_host_is_restarted(job_spec, tmp_path):
    run(job_spec, tmp_path / "a")
    old = stage_host.current_host().pid
    os.kill(old, signal.SIGKILL)
    time.sleep(0.2)
    outcome = run(job_spec, tmp_path / "b")
    assert set(outcome.stage_status.values()) == {"succeeded"}
    assert stage_host.current_host().pid != old


def test_cancel_kills_resident_host_within_a_second(job_spec, tmp_path):
    from meeting_pipeline.errors import PipelineCancelledError
    from meeting_pipeline.workdir import artifact_path

    wd = tmp_path / "wd"
    seen: list[float] = []
    hit: list[float] = []

    def is_cancelled():
        # Hủy 1 s sau khi VAD xong, tức lúc ASR (treo) đang chạy trong host.
        if not artifact_path(wd, Stage.VAD).exists():
            return False
        seen.append(time.monotonic())
        if seen[-1] - seen[0] >= 1.0:
            hit.append(seen[-1])
            return True
        return False

    with pytest.raises(PipelineCancelledError) as exc:
        run(job_spec, wd, "timeout", is_cancelled=is_cancelled)
    assert exc.value.stage is Stage.ASR
    assert time.monotonic() - hit[0] < 2
    assert stage_host.current_host() is None
    assert not artifact_path(wd, Stage.ASR).exists()


def test_cancel_between_stages_keeps_the_idle_host(job_spec, tmp_path):
    from meeting_pipeline.errors import PipelineCancelledError
    from meeting_pipeline.workdir import artifact_path

    wd = tmp_path / "wd"
    with pytest.raises(PipelineCancelledError):
        run(job_spec, wd, is_cancelled=lambda: artifact_path(wd, Stage.VAD).exists())
    assert stage_host.current_host().alive()


def test_host_crash_is_transient_and_host_is_dropped(job_spec, tmp_path, monkeypatch):
    monkeypatch.setattr(
        stage_host,
        "host_command",
        lambda python: [sys.executable, "-c", "import sys; sys.stdin.readline(); sys.exit(3)"],
    )
    with pytest.raises(TransientPipelineError) as exc:
        runner.run_job(job_spec, workdir=tmp_path / "wd")
    assert exc.value.code is ErrorCode.STAGE_CRASHED
    assert stage_host.current_host() is None


def test_exit_zero_without_artifact_is_invalid_output(job_spec, tmp_path, monkeypatch):
    script = (
        "import sys, json\n"
        "for line in sys.stdin:\n"
        "    print(json.dumps({'event': 'exit', 'code': 0}), flush=True)\n"
    )
    monkeypatch.setattr(stage_host, "host_command", lambda python: [sys.executable, "-c", script])
    with pytest.raises(PermanentPipelineError) as exc:
        runner.run_job(job_spec, workdir=tmp_path / "wd")
    assert exc.value.code is ErrorCode.PIPELINE_OUTPUT_INVALID


def test_resident_can_be_disabled(job_spec, tmp_path, monkeypatch):
    monkeypatch.setenv("PIPELINE_RESIDENT", "0")
    run(job_spec, tmp_path / "wd")
    assert stage_host.current_host() is None


def test_unexpected_error_drops_the_host(job_spec, tmp_path, monkeypatch):
    """Lỗi CUDA không phải hết bộ nhớ làm hỏng cả process: job sau phải có host mới."""
    (tmp_path / "sitecustomize.py").write_text(
        "from meeting_pipeline.stages import base\n"
        "original = base.execute_stage\n"
        "def execute_stage(stage, *a, **k):\n"
        "    if stage.value == 'asr':\n"
        "        raise RuntimeError('CUDA error: unknown error')\n"
        "    return original(stage, *a, **k)\n"
        "base.execute_stage = execute_stage\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    with pytest.raises(PermanentPipelineError) as info:
        run(job_spec, tmp_path / "wd")
    assert info.value.code is ErrorCode.INTERNAL_ERROR
    assert stage_host.current_host() is None
