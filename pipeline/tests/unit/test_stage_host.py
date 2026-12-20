"""Host thường trú (`serve-stages`): một process chạy nhiều stage, giữ model giữa các job."""

import contextlib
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


def _short_policy() -> TimeoutPolicy:
    stages = {s: StageTimeout(base_sec=20, per_audio_sec=0) for s in TimeoutPolicy().stages}
    return TimeoutPolicy(stages=stages)


def _patch_host(tmp_path, monkeypatch, body: str) -> None:
    (tmp_path / "sitecustomize.py").write_text(body, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))


def test_invalid_utf8_on_host_stdout_does_not_lose_the_exit_event(job_spec, tmp_path, monkeypatch):
    """Thư viện native in byte rác ra stdout: không được làm chết luồng đọc sự kiện."""
    _patch_host(
        tmp_path,
        monkeypatch,
        "import os\n"
        "from meeting_pipeline.stages import base\n"
        "original = base.execute_stage\n"
        "def execute_stage(stage, *a, **k):\n"
        "    os.write(1, b'\\xff\\xfe junk\\n')\n"
        "    return original(stage, *a, **k)\n"
        "base.execute_stage = execute_stage\n",
    )
    started = time.monotonic()
    outcome = run(job_spec, tmp_path / "wd", timeouts=_short_policy())
    assert set(outcome.stage_status.values()) == {"succeeded"}
    assert time.monotonic() - started < 20


def test_stray_output_without_newline_does_not_swallow_the_exit_event(
    job_spec, tmp_path, monkeypatch
):
    _patch_host(
        tmp_path,
        monkeypatch,
        "import sys\n"
        "from meeting_pipeline import cli\n"
        "original = cli.run_stage\n"
        "def run_stage(*a, **k):\n"
        "    code = original(*a, **k)\n"
        "    sys.stdout.write('stray text')\n"
        "    return code\n"
        "cli.run_stage = run_stage\n",
    )
    started = time.monotonic()
    outcome = run(job_spec, tmp_path / "wd", timeouts=_short_policy())
    assert set(outcome.stage_status.values()) == {"succeeded"}
    assert time.monotonic() - started < 20


WORKER = """
import json, sys, threading, time
from pathlib import Path
from meeting_pipeline import stage_host
from meeting_pipeline.runner import run_job
from meeting_pipeline.schemas import JobSpec

def report():
    while stage_host.current_host() is None or stage_host.current_host().pid is None:
        time.sleep(0.05)
    print(stage_host.current_host().pid, flush=True)

threading.Thread(target=report, daemon=True).start()
spec = JobSpec.model_validate_json(Path(sys.argv[1]).read_text())
run_job(spec, workdir=Path(sys.argv[2]), backend="fake", env={"FAKE_SCENARIO": "timeout"})
"""


def test_busy_host_dies_with_a_killed_worker(job_spec, tmp_path):
    """Worker bị SIGKILL giữa stage: host không được giữ GPU tới khi stage chạy xong."""
    import subprocess

    spec_file = tmp_path / "spec.json"
    spec_file.write_text(job_spec.model_dump_json(), encoding="utf-8")
    worker = subprocess.Popen(
        [sys.executable, "-c", WORKER, str(spec_file), str(tmp_path / "wd")],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        host_pid = int(worker.stdout.readline())
        time.sleep(1.0)
        assert alive(host_pid)
        worker.kill()
        worker.wait()
        deadline = time.monotonic() + 5
        while alive(host_pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not alive(host_pid)
    finally:
        worker.kill()
        with contextlib.suppress(ProcessLookupError, NameError):
            os.killpg(host_pid, signal.SIGKILL)


def test_concurrent_jobs_share_the_host_one_stage_at_a_time(job_spec, tmp_path):
    """Hai job cùng lúc trên một host: mỗi job phải nhận đúng sự kiện của stage mình."""
    import threading

    run(job_spec, tmp_path / "warm")
    results: dict[str, object] = {}

    def job(name: str) -> None:
        try:
            results[name] = run(job_spec, tmp_path / name)
        except Exception as exc:  # noqa: BLE001 - ghi lại để assert ở luồng chính
            results[name] = exc

    threads = [threading.Thread(target=job, args=(n,)) for n in ("a", "b", "c")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    for name in ("a", "b", "c"):
        outcome = results[name]
        assert not isinstance(outcome, Exception), outcome
        assert set(outcome.stage_status.values()) == {"succeeded"}
