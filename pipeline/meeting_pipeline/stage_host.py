"""Host thường trú: một subprocess chạy lần lượt nhiều stage, giữ model giữa các job.

Runner mặc định (`PIPELINE_RESIDENT=1`) gửi stage cho host thay vì mở subprocess mới, nên Whisper
và pyannote chỉ nạp một lần (engine cache model trong process, `engines.clear_model_caches`).
Giữ nguyên bảo đảm của runner: host chạy trong process group riêng; quá timeout, bị hủy,
callback lỗi hay host chết thì kill cả group và bỏ host, job sau khởi động host mới (VRAM được
giải phóng). `PIPELINE_RESIDENT=0` quay về mỗi stage một subprocess.

Giao thức (stdin/stdout, mỗi dòng một JSON):

- Runner gửi `{"stage": "asr", "workdir": "...", "backend": "fake"|"real"|null}`.
- Host in các sự kiện của `run-stage` (`progress`, `notice`, `done`) rồi
  `{"event": "exit", "code": N}`, N là exit code mà `run-stage` sẽ trả (0, 10, 20).
- Runner gửi `{"warm_up": true, "backend": ...}` để nạp sẵn model, host trả
  `{"event": "warm", "error_code": ...}`.
"""

from __future__ import annotations

import atexit
import contextlib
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
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import IO

from meeting_pipeline.errors import (
    EXIT_PERMANENT,
    ErrorCode,
    PipelineError,
    StageTimeoutError,
)
from meeting_pipeline.schemas import Stage

log = logging.getLogger("meeting_pipeline.runner")

ProgressFn = Callable[[Stage, float], None]
EventFn = Callable[[dict], None]


def resident_enabled(env: Mapping[str, str] | None = None) -> bool:
    return {**os.environ, **(env or {})}.get("PIPELINE_RESIDENT", "1").strip() != "0"


def host_command(python: str) -> list[str]:
    return [python, "-m", "meeting_pipeline", "serve-stages"]


# ------------------------------------------------------------------ phía host


def _die_with_parent(parent: int, interval: float = 0.5) -> None:
    """Worker bị SIGKILL thì host (process group riêng) không nhận tín hiệu nào và vẫn giữ GPU
    tới khi stage đang chạy xong. Thấy đổi process cha thì kill cả group của host."""
    while os.getppid() == parent:
        time.sleep(interval)
    os.killpg(os.getpgrp(), signal.SIGKILL)


def load_models(backend: str | None) -> str | None:
    """Nạp sẵn model của asr, diarize và thư viện của LLM. Trả mã lỗi đầu tiên, None là đủ cả.

    Một phần lỗi không chặn phần khác: stage tương ứng sẽ tự nạp lại và báo lỗi khi có job.
    """
    from meeting_pipeline import engines, llm, registry

    error: str | None = None
    if (backend or registry.current_backend()) == "fake":
        return error
    for create in (engines.asr_engine, engines.diarize_engine, llm.provider):
        try:
            load = getattr(create(), "warm_up", None)
            if load is not None:
                load()
        except PipelineError as e:
            error = error or e.code.value
        except Exception as e:
            # Chỉ ghi loại lỗi: message của thư viện có thể chứa đường dẫn (PRIV-10).
            error = error or type(e).__name__
    return error


def serve(stdin: IO[str] = sys.stdin, stdout: IO[str] = sys.stdout) -> int:
    """Vòng lặp của `serve-stages`: mỗi dòng request chạy một stage như `run-stage`."""
    from meeting_pipeline.cli import run_stage

    parent = os.environ.get("PIPELINE_HOST_PARENT", "")
    if parent.isdigit() and os.getpgrp() == os.getpid():  # host do runner mở
        threading.Thread(target=_die_with_parent, args=(int(parent),), daemon=True).start()
    for line in stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            if req.get("warm_up"):
                reply = {"event": "warm", "error_code": load_models(req.get("backend"))}
            else:
                code = run_stage(Stage(req["stage"]), Path(req["workdir"]), req.get("backend"))
                reply = {"event": "exit", "code": code}
        except (ValueError, KeyError, TypeError):
            log.error("request không hợp lệ cho host thường trú")
            reply = {"event": "exit", "code": EXIT_PERMANENT}
        # Dòng mới đứng trước: chữ lạc không có newline (thư viện in ra stdout) không dính vào
        # sự kiện exit; runner bỏ qua dòng trống.
        print("\n" + json.dumps(reply), file=stdout, flush=True)
    return 0


# ------------------------------------------------------------------ phía runner


def _parse_event(line: str) -> dict | None:
    """Đọc một sự kiện JSON; chữ lạc dính phía trước (in không có newline) thì cắt bỏ."""
    for start in (0, line.find('{"event"')):
        if start < 0:
            continue
        try:
            event = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(event, dict):
            return event
    return None


class StageHost:
    def __init__(self, python: str, env: Mapping[str, str]) -> None:
        self.python = python
        self.env = dict(env)
        self._proc: subprocess.Popen[str] | None = None
        self._events: queue.Queue[dict] = queue.Queue()
        self._stderr_tail: deque[str] = deque(maxlen=20)
        # Một host chạy một stage một lúc; job song song xếp hàng thay vì đọc lẫn sự kiện.
        self._busy = threading.Lock()

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    def alive(self) -> bool:
        proc = self._proc  # luồng khác có thể close() giữa hai lần đọc
        return proc is not None and proc.poll() is None

    def matches(self, python: str, env: Mapping[str, str]) -> bool:
        return self.python == python and self.env == dict(env)

    def _start(self) -> None:
        self.close()
        self._events = queue.Queue()
        proc = subprocess.Popen(
            host_command(self.python),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # Byte không phải UTF-8 từ thư viện native không được làm chết luồng đọc.
            errors="replace",
            start_new_session=True,
            env={**self.env, "PIPELINE_HOST_PARENT": str(os.getpid())},
        )
        self._proc = proc
        events = self._events

        def read_stdout() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                event = _parse_event(line)
                if event is None:
                    continue
                events.put(event)

        def read_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                self._stderr_tail.append(line.rstrip())

        for fn in (read_stdout, read_stderr):
            threading.Thread(target=fn, daemon=True).start()

    def _send(self, request: dict) -> None:
        for attempt in range(2):
            if not self.alive():
                self._start()
            assert self._proc is not None and self._proc.stdin is not None
            try:
                self._proc.stdin.write(json.dumps(request) + "\n")
                self._proc.stdin.flush()
                return
            except (BrokenPipeError, OSError):
                # Host vừa chết giữa hai job: khởi động lại một lần.
                if attempt:
                    raise
                self.close()

    def warm_up(self, *, backend: str | None, timeout_sec: float) -> str | None:
        """Bảo host nạp sẵn model và chờ xong. Trả mã lỗi, None là đã sẵn sàng.

        Giữ `_busy` trong lúc nạp: job tới giữa chừng xếp hàng trong `run()` như khi host bận.
        """
        with self._busy:
            self._send({"warm_up": True, "backend": backend})
            deadline = time.monotonic() + timeout_sec
            while time.monotonic() < deadline:
                with contextlib.suppress(queue.Empty):
                    event = self._events.get(timeout=0.1)
                    if event.get("event") == "warm":
                        return event.get("error_code")
                if not self.alive():
                    return ErrorCode.STAGE_CRASHED.value
            self.close()
            return ErrorCode.STAGE_TIMEOUT.value

    def run(
        self,
        stage: Stage,
        workdir: Path,
        *,
        backend: str | None,
        timeout_sec: float,
        on_progress: ProgressFn,
        on_tick: Callable[[], None] | None = None,
        on_notice: EventFn | None = None,
    ) -> int:
        """Chạy một stage trong host, trả exit code như `run-stage`.

        Quá `timeout_sec` thì kill host và raise `StageTimeoutError`. Callback lỗi (hủy,
        heartbeat) cũng kill host rồi raise tiếp. Host chết giữa chừng thì trả exit code của nó.
        Job khác đang dùng host thì chờ (vẫn gọi `on_tick` để hủy được); thời gian chờ không tính
        vào `timeout_sec`.
        """
        while not self._busy.acquire(timeout=0.1):
            if on_tick is not None:
                on_tick()
        try:
            return self._run_locked(
                stage,
                workdir,
                backend=backend,
                timeout_sec=timeout_sec,
                on_progress=on_progress,
                on_tick=on_tick,
                on_notice=on_notice,
            )
        finally:
            self._busy.release()

    def _run_locked(
        self,
        stage: Stage,
        workdir: Path,
        *,
        backend: str | None,
        timeout_sec: float,
        on_progress: ProgressFn,
        on_tick: Callable[[], None] | None,
        on_notice: EventFn | None,
    ) -> int:
        try:
            self._send({"stage": stage.value, "workdir": str(workdir), "backend": backend})
            deadline = time.monotonic() + timeout_sec
            while True:
                with contextlib.suppress(queue.Empty):
                    event = self._events.get(timeout=0.1)
                    kind = event.get("event")
                    if kind == "progress":
                        on_progress(stage, float(event.get("value", 0.0)))
                    elif kind == "notice" and on_notice is not None:
                        on_notice(event)
                    elif kind == "exit":
                        return int(event.get("code", EXIT_PERMANENT))
                if on_tick is not None:
                    on_tick()
                if not self.alive():
                    return self._drain_after_death()
                if time.monotonic() > deadline:
                    log.warning("stage %s quá %.0f s, đã kill host", stage.value, timeout_sec)
                    self.close()
                    raise StageTimeoutError(stage, timeout_sec=timeout_sec)
        except BaseException:
            # Hủy, heartbeat lỗi, KeyboardInterrupt: không để stage chạy tiếp (vẫn giữ GPU).
            self.close()
            raise

    def _drain_after_death(self) -> int:
        assert self._proc is not None
        returncode = self._proc.wait()
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            try:
                event = self._events.get(timeout=0.1)
            except queue.Empty:
                break
            if event.get("event") == "exit":
                return int(event.get("code", EXIT_PERMANENT))
        log.debug("host thường trú thoát mã %s, stderr %d dòng", returncode, len(self._stderr_tail))
        return returncode if returncode != 0 else -1

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            with contextlib.suppress(OSError):
                if stream is not None:
                    stream.close()


_shared: StageHost | None = None
_lock = threading.Lock()


def shared_host(python: str, env: Mapping[str, str]) -> StageHost:
    """Host dùng chung của process worker. Đổi interpreter hay env thì thay host mới."""
    global _shared
    with _lock:
        if _shared is not None and not _shared.matches(python, env):
            _shared.close()
            _shared = None
        if _shared is None:
            _shared = StageHost(python, env)
        return _shared


def current_host() -> StageHost | None:
    return _shared


def reset_shared_host() -> None:
    global _shared
    with _lock:
        if _shared is not None:
            _shared.close()
        _shared = None


atexit.register(reset_shared_host)
