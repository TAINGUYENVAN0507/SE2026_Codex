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

from meeting_pipeline.errors import EXIT_PERMANENT, StageTimeoutError
from meeting_pipeline.schemas import Stage

log = logging.getLogger("meeting_pipeline.runner")

ProgressFn = Callable[[Stage, float], None]
EventFn = Callable[[dict], None]


def resident_enabled(env: Mapping[str, str] | None = None) -> bool:
    return {**os.environ, **(env or {})}.get("PIPELINE_RESIDENT", "1").strip() != "0"


def host_command(python: str) -> list[str]:
    return [python, "-m", "meeting_pipeline", "serve-stages"]


# ------------------------------------------------------------------ phía host


def serve(stdin: IO[str] = sys.stdin, stdout: IO[str] = sys.stdout) -> int:
    """Vòng lặp của `serve-stages`: mỗi dòng request chạy một stage như `run-stage`."""
    from meeting_pipeline.cli import run_stage

    for line in stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            code = run_stage(Stage(req["stage"]), Path(req["workdir"]), req.get("backend"))
        except (ValueError, KeyError, TypeError):
            log.error("request không hợp lệ cho host thường trú")
            code = EXIT_PERMANENT
        print(json.dumps({"event": "exit", "code": code}), file=stdout, flush=True)
    return 0


# ------------------------------------------------------------------ phía runner


class StageHost:
    def __init__(self, python: str, env: Mapping[str, str]) -> None:
        self.python = python
        self.env = dict(env)
        self._proc: subprocess.Popen[str] | None = None
        self._events: queue.Queue[dict] = queue.Queue()
        self._stderr_tail: deque[str] = deque(maxlen=20)

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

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
            start_new_session=True,
            env=self.env,
        )
        self._proc = proc
        events = self._events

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
        """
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
