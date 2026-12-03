"""Hồi quy bộ đếm smoke không nhầm resource tracker với server worker (BE-16)."""

from pathlib import Path

from scripts.count_api_workers import count_api_workers


def _process(root: Path, pid: int, parent: int, command: bytes, state: str = "S") -> None:
    process = root / str(pid)
    process.mkdir()
    (process / "stat").write_text(f"{pid} (python) {state} {parent} 0 0", encoding="utf-8")
    (process / "cmdline").write_bytes(command)


def test_worker_count_excludes_resource_tracker_and_unrelated_processes(tmp_path: Path) -> None:
    """Bốn worker và một resource tracker phải được tính là bốn worker."""
    _process(tmp_path, 1, 0, b"uvicorn\0app.main:create_app\0--workers\04")
    _process(tmp_path, 9, 1, b"python\0-c\0from multiprocessing.resource_tracker import main")
    spawn = b"python\0-c\0from multiprocessing.spawn import spawn_main; spawn_main()"
    for pid in range(10, 14):
        _process(tmp_path, pid, 1, spawn)
    _process(tmp_path, 20, 1, spawn, state="Z")
    _process(tmp_path, 21, 10, spawn)
    _process(tmp_path, 22, 0, b"python\0-c\0count_api_workers()")
    assert count_api_workers(tmp_path, expected=4) == 4


def test_worker_count_detects_missing_worker(tmp_path: Path) -> None:
    """Resource tracker không được bù cho server worker còn thiếu."""
    _process(tmp_path, 9, 1, b"python\0-c\0from multiprocessing.resource_tracker import main")
    for pid in range(10, 13):
        _process(tmp_path, pid, 1, b"python\0-c\0from multiprocessing.spawn import spawn_main")
    assert count_api_workers(tmp_path, expected=4) == 3


def test_single_worker_counts_uvicorn_pid_one(tmp_path: Path) -> None:
    """Uvicorn với một worker chạy server ngay ở PID 1."""
    _process(tmp_path, 1, 0, b"uvicorn\0app.main:create_app")
    assert count_api_workers(tmp_path, expected=1) == 1
