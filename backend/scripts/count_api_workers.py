"""Đếm server worker Uvicorn trong namespace process của container API (BE-16)."""

from pathlib import Path


def count_api_workers(proc_root: Path, expected: int) -> int:
    """Bỏ qua resource tracker và process kiểm tra khi đếm worker còn sống."""
    if expected == 1:
        return int(b"uvicorn" in (proc_root / "1" / "cmdline").read_bytes())

    workers = 0
    for process in proc_root.iterdir():
        if not process.name.isdigit() or process.name == "1":
            continue
        try:
            fields = (process / "stat").read_text().rsplit(") ", 1)[1].split()
            command = (process / "cmdline").read_bytes()
        except FileNotFoundError:
            # Process có thể kết thúc giữa lúc liệt kê /proc và đọc dữ liệu.
            continue
        if (
            fields[0] != "Z"
            and int(fields[1]) == 1
            and b"multiprocessing.spawn" in command
            and b"spawn_main" in command
        ):
            workers += 1
    return workers
