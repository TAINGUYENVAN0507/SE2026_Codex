"""Stage runner: chạy cả pipeline cho một job (AI-04).

Worker của backend gọi `run_job()`. Runner chịu trách nhiệm ở cấp stage:

- Mỗi stage chạy trong subprocess, trong process group riêng: mặc định là host thường trú
  (`stage_host`, `PIPELINE_RESIDENT=1`) giữ model giữa các job; `PIPELINE_RESIDENT=0` mở
  `python -m meeting_pipeline run-stage` mới cho mỗi stage. Quá timeout thì kill cả group,
  kể cả ffmpeg con.
- Timeout tính theo thời lượng audio: `base_sec + per_audio_sec × duration_sec`.
- Checkpoint: stage đã có artifact hợp lệ thì bỏ qua, nên retry không chạy lại ASR
  khi chỉ summary lỗi.
- Diarization không bao giờ chặn transcript: lỗi permanent, hoặc lỗi ở lượt cuối,
  thì ghi output fallback 1 speaker và đi tiếp.
- Kiểm tra hủy job giữa các stage.

Worker (B) chịu trách nhiệm ở cấp job: lease, heartbeat, số lượt retry, persist.
Mọi callback được gọi trên thread của người gọi `run_job()`.
"""

from __future__ import annotations

import contextlib
import functools
import json
import logging
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from meeting_pipeline import notices, stage_host
from meeting_pipeline.engines.remote import inference_timeout_sec
from meeting_pipeline.errors import (
    EXIT_PERMANENT,
    EXIT_TRANSIENT,
    ErrorCode,
    ErrorReport,
    PermanentPipelineError,
    PipelineCancelledError,
    PipelineError,
    StageTimeoutError,
    TransientPipelineError,
)
from meeting_pipeline.fallbacks import diarization_fallback
from meeting_pipeline.schemas import (
    ARTIFACT_FILES,
    RTTM_FILE,
    STAGES,
    JobSpec,
    PipelineWarning,
    PreprocessOutput,
    Stage,
    error_file,
)
from meeting_pipeline.workdir import (
    artifact_path,
    has_valid_artifact,
    read_artifact,
    write_job,
    write_json_atomic,
)

log = logging.getLogger("meeting_pipeline.runner")

StageStatus = Literal["succeeded", "skipped", "fallback"]
ProgressFn = Callable[[Stage, float], None]
StageDoneFn = Callable[[Stage, Path], None]
CancelledFn = Callable[[], bool]
HeartbeatFn = Callable[[], None]
TickFn = Callable[[], None]
EventFn = Callable[[dict], None]

INVALIDATION_MARKER = ".from_stage_applied"
# Khoảng thời gian tối thiểu giữa hai lần gọi `is_cancelled` khi stage đang chạy, để
# worker không phải query DB mỗi 0.1 s.
CANCEL_POLL_SEC = 1.0
# Đọc model từ ổ HDD khi máy vừa bật mất khoảng 4 phút (đo 2026-12-24); quá hạn này coi là treo.
WARM_UP_TIMEOUT_SEC = 900.0

# Tỉ trọng ước lượng của từng stage trong tổng thời gian, dùng cho thanh progress.
STAGE_WEIGHTS: dict[Stage, float] = {
    Stage.PREPROCESS: 0.05,
    Stage.VAD: 0.05,
    Stage.ASR: 0.50,
    Stage.DIARIZE: 0.20,
    Stage.MERGE: 0.05,
    Stage.SUMMARIZE: 0.15,
}


def overall_progress(stage: Stage, value: float) -> float:
    """Đổi progress trong một stage thành progress của cả job (0..1)."""
    done = sum(STAGE_WEIGHTS[s] for s in STAGES[: STAGES.index(stage)])
    return round(done + STAGE_WEIGHTS[stage] * min(max(value, 0.0), 1.0), 3)


@dataclass(frozen=True)
class StageTimeout:
    base_sec: float
    per_audio_sec: float


# Hiệu chỉnh timeout từ benchmark (AI-13): per_audio_sec = 2 × RTF lớn nhất đo được của stage,
# làm tròn lên; base_sec giữ 300 s cho stage nạp model (đã nằm trong RTF đo được, nên chỉ là dự
# phòng). RTF lớn nhất thường là audio ngắn nhất, vì thời gian nạp model chia cho ít giây audio
# hơn. Nguồn: evaluation/performance/results/ (máy i7-10750H 12 luồng, GTX 1650 Ti 4 GB):
#   preprocess  0.012 · vad 0.024 · merge 0.0095 (mọi lần đo)
#   asr  GPU 0.178 (5')       · CPU 0.926 (1', int8)           → GPU 0.4 · CPU 2.0
#   diarize  GPU 0.117 (5')   · CPU 0.988 (1')                 → GPU 0.25 · CPU 2.0
#   summarize: chỉ đo khi LLM tắt (0.005); thời gian thật phụ thuộc mạng và API, giữ giá trị cũ.
# `tests/unit/test_timeout_calibration.py` đọc lại các thư mục kết quả đó: đo được RTF chậm hơn thì
# test đỏ cho tới khi sửa bảng này. Kiểm 60' bằng số đo, không bằng ngoại suy.
CPU_TIMEOUTS: dict[Stage, StageTimeout] = {
    Stage.PREPROCESS: StageTimeout(120, 0.05),
    Stage.VAD: StageTimeout(120, 0.05),
    Stage.ASR: StageTimeout(300, 2.0),
    Stage.DIARIZE: StageTimeout(300, 2.0),
    Stage.MERGE: StageTimeout(60, 0.02),
    Stage.SUMMARIZE: StageTimeout(300, 0.1),
}
GPU_TIMEOUTS: dict[Stage, StageTimeout] = {
    **CPU_TIMEOUTS,
    Stage.ASR: StageTimeout(300, 0.4),
    Stage.DIARIZE: StageTimeout(300, 0.25),
}
MAX_TIMEOUT_SCALE = 10.0


@dataclass(frozen=True)
class TimeoutPolicy:
    """Timeout của từng stage = `base_sec + per_audio_sec × thời lượng audio`.

    Mặc định là bảng CPU (chậm nhất, an toàn nhất). `from_env()` chọn bảng GPU cho `asr` và
    `diarize` khi chúng chạy trên GPU.
    """

    stages: Mapping[Stage, StageTimeout] = field(default_factory=lambda: dict(CPU_TIMEOUTS))
    # Trước khi preprocess xong chưa biết thời lượng thật, dùng giới hạn trên.
    unknown_duration_sec: float = 3600

    def timeout_for(self, stage: Stage, duration_sec: float | None) -> float:
        t = self.stages[stage]
        duration = self.unknown_duration_sec if duration_sec is None else duration_sec
        return t.base_sec + t.per_audio_sec * duration

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> TimeoutPolicy:
        """Chọn bảng theo thiết bị của từng stage và nhân với `PIPELINE_TIMEOUT_SCALE`.

        - `asr`: `ASR_DEVICE` (mặc định `cuda`; `cuda` là GPU, giá trị khác là CPU).
        - `diarize`: `DIARIZATION_DEVICE`; `auto` theo `ASR_DEVICE`, vì runner (venv của
          backend) không import được torch để hỏi GPU. Image worker đặt hai biến này cùng bản.
        - `INFERENCE_URL`, `INFERENCE_URL_FILE`: `asr` và `diarize` được cộng thêm
          `INFERENCE_TIMEOUT_SEC`.
        - `PIPELINE_TIMEOUT_SCALE` (1 đến 10): máy chậm hơn máy đã đo thì nhân thêm.
        """
        env = os.environ if env is None else env
        asr_gpu = env.get("ASR_DEVICE", "cuda") == "cuda"
        diarize_device = env.get("DIARIZATION_DEVICE", "auto")
        diarize_gpu = asr_gpu if diarize_device == "auto" else diarize_device == "cuda"
        try:
            scale = float(env.get("PIPELINE_TIMEOUT_SCALE", "1"))
        except ValueError:
            scale = 0.0
        if not 1.0 <= scale <= MAX_TIMEOUT_SCALE:
            raise PermanentPipelineError(
                ErrorCode.INTERNAL_ERROR,
                None,
                f"PIPELINE_TIMEOUT_SCALE phải là số từ 1 đến {MAX_TIMEOUT_SCALE:g}",
            )
        stages = dict(CPU_TIMEOUTS)
        if asr_gpu:
            stages[Stage.ASR] = GPU_TIMEOUTS[Stage.ASR]
        if diarize_gpu:
            stages[Stage.DIARIZE] = GPU_TIMEOUTS[Stage.DIARIZE]
        # File địa chỉ có thể đang rỗng và có server ngay sau đó, nên cũng được cộng.
        if any(env.get(name, "").strip() for name in ("INFERENCE_URL", "INFERENCE_URL_FILE")):
            # Server treo hết hạn của nó thì engine local vẫn còn đủ thời gian chạy (remote.py).
            try:
                wait = inference_timeout_sec(env)
            except PermanentPipelineError:
                wait = 0.0  # cấu hình sai thì engine chạy tại chỗ, không chờ server
            for stage in (Stage.ASR, Stage.DIARIZE):
                t = stages[stage]
                stages[stage] = StageTimeout(t.base_sec + wait, t.per_audio_sec)
        return cls(
            stages={
                stage: StageTimeout(t.base_sec * scale, t.per_audio_sec * scale)
                for stage, t in stages.items()
            }
        )


@dataclass
class PipelineOutcome:
    stage_status: dict[Stage, StageStatus]
    transcript_path: Path | None
    summary_path: Path | None
    warnings: list[PipelineWarning]
    timings: dict[Stage, float]


def _event(
    name: str,
    spec: JobSpec,
    stage: Stage,
    *,
    status: str | None = None,
    error_code: str | None = None,
    duration_sec: float | None = None,
    level: int = logging.INFO,
) -> None:
    """Ghi một sự kiện có cấu trúc (AI-18), field theo `tasks/ROADMAP.md` mục Field log.

    Chỉ có id, tên stage, mã lỗi và số: không có text transcript, tiêu đề hay đường dẫn,
    để lọc theo `job_id` mà không làm lộ nội dung cuộc họp (PRIV-10).
    """
    fields: dict[str, object] = {
        "event": name,
        "job_id": spec.job_id,
        "meeting_id": spec.meeting_id,
        "stage": stage.value,
        "attempt": spec.attempt,
    }
    if status is not None:
        fields["status"] = status
    if error_code is not None:
        fields["error_code"] = error_code
    if duration_sec is not None:
        fields["duration_sec"] = duration_sec
    log.log(level, name, extra=fields)


def _log_notice(spec: JobSpec, stage: Stage, event: dict) -> None:
    """Cảnh báo từ tiến trình stage (`notices.py`), ghi vào log của worker kèm id của job."""
    raw = event.get("fields")
    fields = notices.allowed(event.get("name"), raw if isinstance(raw, dict) else {})
    if fields is None:
        return
    ids = {"job_id": spec.job_id, "meeting_id": spec.meeting_id, "attempt": spec.attempt}
    name = str(event["name"])
    log.warning(name, extra={**fields, **ids, "event": name, "stage": stage.value})


def _noop_progress(stage: Stage, value: float) -> None:
    pass


def _noop_done(stage: Stage, path: Path) -> None:
    pass


def _never_cancelled() -> bool:
    return False


def _noop_heartbeat() -> None:
    pass


class _Every:
    """`due()` trả True ngay lần đầu, sau đó khi đã qua ít nhất `interval_sec` (monotonic)."""

    def __init__(self, interval_sec: float) -> None:
        self._interval = interval_sec
        self._last: float | None = None

    def due(self) -> bool:
        now = time.monotonic()
        if self._last is None or now - self._last >= self._interval:
            self._last = now
            return True
        return False


def run_job(
    spec: JobSpec,
    *,
    workdir: Path,
    on_progress: ProgressFn = _noop_progress,
    on_stage_done: StageDoneFn = _noop_done,
    is_cancelled: CancelledFn = _never_cancelled,
    on_heartbeat: HeartbeatFn = _noop_heartbeat,
    heartbeat_sec: float = 15.0,
    timeouts: TimeoutPolicy | None = None,
    backend: str | None = None,
    env: Mapping[str, str] | None = None,
) -> PipelineOutcome:
    """Chạy pipeline cho `spec` trong `workdir`.

    Raise `PermanentPipelineError`, `TransientPipelineError` (gồm `StageTimeoutError`)
    hoặc `PipelineCancelledError`. Artifact của các stage đã xong vẫn nằm trong
    workdir, nên lần retry sau chạy tiếp từ checkpoint.

    `on_heartbeat` được gọi khi bắt đầu và ít nhất mỗi `heartbeat_sec`, kể cả khi một
    stage chạy lâu mà không báo progress, để worker gia hạn lease. `is_cancelled` được
    kiểm trước mỗi stage và khoảng mỗi giây trong lúc stage chạy; bị hủy thì kill stage
    và raise `PipelineCancelledError`. Callback nào ném lỗi thì stage đang chạy bị kill
    rồi lỗi được raise lại.
    """
    timeouts = timeouts or TimeoutPolicy.from_env({**os.environ, **(env or {})})
    workdir.mkdir(parents=True, exist_ok=True)
    write_job(workdir, spec)
    beat_due = _Every(heartbeat_sec)
    cancel_due = _Every(CANCEL_POLL_SEC)
    if beat_due.due():
        on_heartbeat()

    def tick(stage: Stage) -> None:
        if beat_due.due():
            on_heartbeat()
        if cancel_due.due() and is_cancelled():
            raise PipelineCancelledError(stage)

    plan = _plan(spec, workdir)
    status: dict[Stage, StageStatus] = {}
    timings: dict[Stage, float] = {}

    for stage in plan:
        if beat_due.due():
            on_heartbeat()
        if is_cancelled():
            raise PipelineCancelledError(stage)

        if has_valid_artifact(workdir, stage):
            status[stage] = "skipped"
            timings[stage] = 0.0
            _event("stage_skipped", spec, stage, status="skipped", duration_sec=0.0)
            on_progress(stage, 1.0)
            on_stage_done(stage, artifact_path(workdir, stage))
            continue

        started = time.monotonic()
        _event("stage_started", spec, stage, status="running")
        try:
            run_stage_fn = (
                _run_stage_resident if stage_host.resident_enabled(env) else _run_stage_subprocess
            )
            run_stage_fn(
                stage,
                workdir,
                timeout_sec=timeouts.timeout_for(stage, _duration(workdir)),
                on_progress=on_progress,
                on_tick=functools.partial(tick, stage),
                on_notice=functools.partial(_log_notice, spec, stage),
                backend=backend,
                env=env,
            )
            status[stage] = "succeeded"
        except PipelineCancelledError:
            # Không fallback khi bị hủy, kể cả ở stage diarize.
            raise
        except PipelineError as e:
            if stage is not Stage.DIARIZE or (e.retryable and not spec.is_last_attempt):
                _event(
                    "stage_failed",
                    spec,
                    stage,
                    status="retry" if e.retryable else "failed",
                    error_code=e.code.value,
                    duration_sec=round(time.monotonic() - started, 3),
                    level=logging.WARNING,
                )
                raise
            log.warning("diarization lỗi (%s), dùng fallback 1 speaker", e.code.value)
            _event(
                "stage_fallback",
                spec,
                stage,
                status="fallback",
                error_code=e.code.value,
                level=logging.WARNING,
            )
            fallback = diarization_fallback(f"diarization lỗi ({e.code.value}), gộp 1 speaker")
            write_json_atomic(artifact_path(workdir, stage), fallback)
            status[stage] = "fallback"
        finally:
            timings[stage] = round(time.monotonic() - started, 3)

        _event("stage_finished", spec, stage, status=status[stage], duration_sec=timings[stage])
        on_progress(stage, 1.0)
        on_stage_done(stage, artifact_path(workdir, stage))

    transcript = artifact_path(workdir, Stage.MERGE)
    summary = artifact_path(workdir, Stage.SUMMARIZE)
    return PipelineOutcome(
        stage_status=status,
        transcript_path=transcript if transcript.exists() else None,
        summary_path=summary if summary.exists() else None,
        warnings=_collect_warnings(workdir, plan),
        timings=timings,
    )


def warm_up(*, backend: str | None = None, env: Mapping[str, str] | None = None) -> bool:
    """Nạp sẵn model vào host thường trú, để cuộc họp đầu tiên không phải chờ đọc model từ đĩa.

    `backend` và `env` phải giống lúc gọi `run_job()`, nếu không host sẽ bị thay bằng host mới.
    Chờ tới khi nạp xong, trả True nếu mọi model đã sẵn sàng. Không ném lỗi: nạp sẵn không được
    thì job vẫn tự nạp như cũ.
    """
    if not stage_host.resident_enabled(env):
        return False
    started = time.monotonic()
    log.info("model_warm_up", extra={"event": "model_warm_up", "status": "loading"})
    try:
        host = stage_host.shared_host(stage_python(), {**os.environ, **(env or {})})
        error = host.warm_up(backend=backend, timeout_sec=WARM_UP_TIMEOUT_SEC)
    except PipelineError as e:
        error = e.code.value
    except Exception as e:
        error = type(e).__name__
    fields: dict[str, object] = {
        "event": "model_warm_up",
        "status": "failed" if error else "ready",
        "duration_sec": round(time.monotonic() - started, 1),
    }
    if error:
        fields["error_code"] = error
    log.log(logging.WARNING if error else logging.INFO, "model_warm_up", extra=fields)
    return error is None


def _plan(spec: JobSpec, workdir: Path) -> list[Stage]:
    """Danh sách stage cần xét, và xóa artifact của các stage phải chạy lại.

    Việc xóa chỉ làm một lần cho mỗi job (đánh dấu bằng `INVALIDATION_MARKER`). Nếu
    không, retry của job `from_stage=asr` sẽ xóa luôn kết quả ASR của lượt trước.
    Không dựa vào `attempt`, vì job bị requeue sau SIGTERM giữ nguyên attempt.
    """
    if spec.from_stage is None:
        return list(STAGES)

    marker = workdir / INVALIDATION_MARKER
    applied = f"{spec.job_id}:{spec.from_stage.value}"
    if not marker.exists() or marker.read_text(encoding="utf-8") != applied:
        for stage in STAGES[STAGES.index(spec.from_stage) :]:
            artifact_path(workdir, stage).unlink(missing_ok=True)
            (workdir / error_file(stage)).unlink(missing_ok=True)
            if stage is Stage.DIARIZE:
                (workdir / RTTM_FILE).unlink(missing_ok=True)
        marker.write_text(applied, encoding="utf-8")

    # Tạo lại tóm tắt từ transcript đã sửa: không cần các stage trước.
    if spec.from_stage is Stage.SUMMARIZE and spec.transcript_override_path:
        return [Stage.SUMMARIZE]
    return list(STAGES)


def _duration(workdir: Path) -> float | None:
    try:
        pre = read_artifact(workdir, Stage.PREPROCESS)
    except (OSError, ValidationError, ValueError):
        return None
    return pre.duration_sec if isinstance(pre, PreprocessOutput) else None


def _collect_warnings(workdir: Path, plan: Sequence[Stage]) -> list[PipelineWarning]:
    """Gom warning từ mọi artifact, bỏ trùng theo (code, stage)."""
    seen: set[tuple[str, Stage]] = set()
    result: list[PipelineWarning] = []
    candidates: list[PipelineWarning] = []
    for stage in plan:
        try:
            candidates.extend(getattr(read_artifact(workdir, stage), "warnings", []))
        except (OSError, ValidationError, ValueError):
            continue
    for w in candidates:
        if (w.code, w.stage) not in seen:
            seen.add((w.code, w.stage))
            result.append(w)
    return result


# ------------------------------------------------------------------ subprocess


def stage_python() -> str:
    """Interpreter chạy subprocess của stage.

    Mặc định là interpreter của người gọi. `PIPELINE_PYTHON` cho phép worker chạy bằng venv của
    backend (không có model) còn stage chạy bằng venv của pipeline có extra `asr`, `diarize`,
    mỗi venv dựng từ lock riêng (image worker, AI-16).
    """
    python = os.environ.get("PIPELINE_PYTHON")
    if not python:
        return sys.executable
    if not (os.path.isfile(python) and os.access(python, os.X_OK)):
        raise PermanentPipelineError(
            ErrorCode.INTERNAL_ERROR, None, "PIPELINE_PYTHON không trỏ tới file chạy được"
        )
    return python


def stage_command(stage: Stage, workdir: Path, backend: str | None = None) -> list[str]:
    cmd = [stage_python(), "-m", "meeting_pipeline", "run-stage", stage.value]
    cmd += ["--workdir", str(workdir)]
    if backend:
        cmd += ["--backend", backend]
    return cmd


def _run_stage_subprocess(
    stage: Stage,
    workdir: Path,
    *,
    timeout_sec: float,
    on_progress: ProgressFn,
    on_tick: TickFn,
    on_notice: EventFn,
    backend: str | None,
    env: Mapping[str, str] | None,
) -> None:
    returncode = run_process(
        stage_command(stage, workdir, backend),
        stage=stage,
        timeout_sec=timeout_sec,
        on_progress=on_progress,
        on_tick=on_tick,
        on_notice=on_notice,
        env=env,
    )
    if returncode == 0:
        if not has_valid_artifact(workdir, stage):
            raise PermanentPipelineError(
                ErrorCode.PIPELINE_OUTPUT_INVALID,
                stage,
                f"stage báo thành công nhưng {ARTIFACT_FILES[stage]} thiếu hoặc sai schema",
            )
        return
    raise _error_from_exit(stage, workdir, returncode)


def _run_stage_resident(
    stage: Stage,
    workdir: Path,
    *,
    timeout_sec: float,
    on_progress: ProgressFn,
    on_tick: TickFn,
    on_notice: EventFn,
    backend: str | None,
    env: Mapping[str, str] | None,
) -> None:
    """Như `_run_stage_subprocess` nhưng chạy trong host thường trú (`stage_host`)."""
    host = stage_host.shared_host(stage_python(), {**os.environ, **(env or {})})
    try:
        returncode = host.run(
            stage,
            workdir,
            backend=backend,
            timeout_sec=timeout_sec,
            on_progress=on_progress,
            on_tick=on_tick,
            on_notice=on_notice,
        )
    except BaseException:
        # Timeout, hủy, callback lỗi: host đã bị kill trong run(), bỏ luôn khỏi chỗ dùng chung.
        stage_host.reset_shared_host()
        raise
    if returncode == 0:
        if not has_valid_artifact(workdir, stage):
            raise PermanentPipelineError(
                ErrorCode.PIPELINE_OUTPUT_INVALID,
                stage,
                f"stage báo thành công nhưng {ARTIFACT_FILES[stage]} thiếu hoặc sai schema",
            )
        return
    error = _error_from_exit(stage, workdir, returncode)
    if returncode not in (EXIT_PERMANENT, EXIT_TRANSIENT) or error.code in (
        ErrorCode.OUT_OF_MEMORY,
        ErrorCode.STAGE_CRASHED,
        ErrorCode.INTERNAL_ERROR,
    ):
        # Hết VRAM, host hỏng, hoặc lỗi không lường trước (ví dụ CUDA lỗi sau khi máy ngủ): process
        # có thể không dùng lại được, bỏ host, lần sau khởi động lại.
        stage_host.reset_shared_host()
    raise error


def _error_from_exit(stage: Stage, workdir: Path, returncode: int) -> PipelineError:
    if returncode in (EXIT_PERMANENT, EXIT_TRANSIENT):
        try:
            report = ErrorReport.model_validate_json(
                (workdir / error_file(stage)).read_text(encoding="utf-8")
            )
            return PipelineError.from_report(report)
        except (OSError, ValidationError, ValueError):
            pass
    cls = PermanentPipelineError if returncode == EXIT_PERMANENT else TransientPipelineError
    # Exit code lạ (bị kill bởi OOM killer, segfault...) được coi là transient.
    return cls(ErrorCode.STAGE_CRASHED, stage, f"subprocess kết thúc với mã {returncode}")


def run_process(
    cmd: Sequence[str],
    *,
    stage: Stage,
    timeout_sec: float,
    on_progress: ProgressFn = _noop_progress,
    on_tick: TickFn | None = None,
    on_notice: EventFn | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Chạy `cmd` trong process group riêng, chuyển sự kiện progress, notice về caller thread.

    `on_tick` được gọi khoảng mỗi 0.1 s trên caller thread trong lúc chờ. Quá
    `timeout_sec` thì SIGKILL cả group và raise `StageTimeoutError`.
    """
    proc = subprocess.Popen(
        list(cmd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        env={**os.environ, **(env or {})},
    )
    events: queue.Queue[dict] = queue.Queue()
    stderr_tail: deque[str] = deque(maxlen=20)

    def read_stdout() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.put(event)

    def read_stderr() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_tail.append(line.rstrip())

    def dispatch(event: dict) -> None:
        if event.get("event") == "progress":
            on_progress(stage, float(event.get("value", 0.0)))
        elif event.get("event") == "notice" and on_notice is not None:
            on_notice(event)

    readers = [threading.Thread(target=f, daemon=True) for f in (read_stdout, read_stderr)]
    for t in readers:
        t.start()

    deadline = time.monotonic() + timeout_sec
    timed_out = False
    try:
        while True:
            with contextlib.suppress(queue.Empty):
                dispatch(events.get(timeout=0.1))
            if on_tick is not None:
                on_tick()
            if proc.poll() is not None:
                break
            if time.monotonic() > deadline:
                timed_out = True
                _kill_group(proc)
                break
    except BaseException:
        # Callback lỗi, KeyboardInterrupt, hoặc worker nhận tín hiệu dừng:
        # không để stage chạy mồ côi (vẫn giữ GPU) sau khi runner đã thoát.
        _kill_group(proc)
        proc.wait()
        raise

    proc.wait()
    for t in readers:
        t.join(timeout=2)
    while not events.empty():
        dispatch(events.get_nowait())

    if timed_out:
        log.warning("stage %s quá %.0f s, đã kill process group", stage.value, timeout_sec)
        raise StageTimeoutError(stage, timeout_sec=timeout_sec)
    if proc.returncode != 0:
        # Không chép nội dung stderr vào log: traceback của thư viện có thể kèm text
        # transcript hoặc đường dẫn (PRIV-10). Chỉ ghi lượng, còn chi tiết nằm ở
        # `<stage>.error.json` (đã được mô tả không lộ message).
        log.debug(
            "stage %s kết thúc mã %s, stderr %d dòng",
            stage.value,
            proc.returncode,
            len(stderr_tail),
        )
    return proc.returncode


def _kill_group(proc: subprocess.Popen[str]) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
