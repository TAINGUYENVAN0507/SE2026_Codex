"""`scripts/demo_local.sh start` trên một bản sao repo giả, mọi lệnh ngoài đều là lệnh giả (SH-06).

Nạp model cùng lúc với build giao diện làm máy demo nghẽn bộ nhớ, Ubuntu (systemd-oomd) tắt bớt
chương trình đang mở. Test giữ thứ tự khởi động và cách xin Ubuntu đừng chọn hệ thống demo.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "demo_local.sh"

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("setsid") is None, reason="script chỉ chạy trên Linux"
)

# Ghi lại lời gọi rồi thoát. `npm run build` chậm hơn hẳn để lộ việc chạy chồng nhau.
STUB = """#!/bin/bash
echo "$(basename "$0") $*" >> "$CALLS"
case "$*" in *"run build"*) sleep 0.5; echo "build xong" >> "$CALLS" ;; esac
"""
# Như systemd-run thật với --scope: ghi lại rồi chạy lệnh phía sau "--".
SYSTEMD_RUN = """#!/bin/bash
echo "systemd-run $*" >> "$CALLS"
while [ "$1" != "--" ]; do shift; done
shift
exec "$@"
"""


def start(tmp_path: Path, *args: str, systemd_run: str | None) -> list[str]:
    root, bin_dir, calls = tmp_path / "repo", tmp_path / "bin", tmp_path / "calls.txt"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "scripts" / SCRIPT.name)
    bin_dir.mkdir()
    stubs = {name: STUB for name in ("docker", "uv", "npm", "curl")}
    stubs["systemd-run"] = systemd_run or "#!/bin/bash\nexit 1\n"
    for name, body in stubs.items():
        (bin_dir / name).write_text(body, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(tmp_path), "CALLS": str(calls)}
    script = str(root / "scripts" / SCRIPT.name)
    subprocess.run(["bash", script, "start", *args], env=env, check=True, timeout=30)
    # Tiến trình nền ghi file sau khi script đã thoát.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        lines = calls.read_text(encoding="utf-8").splitlines()
        if any(line.startswith("uv ") and "app.worker.runner" in line for line in lines):
            return lines
        time.sleep(0.05)
    raise AssertionError(f"worker không được khởi động: {lines}")


def position(lines: list[str], text: str) -> int:
    return next(i for i, line in enumerate(lines) if text in line)


def test_worker_starts_loading_models_only_after_the_web_build(tmp_path):
    lines = start(tmp_path, "--lan", systemd_run=SYSTEMD_RUN)

    assert position(lines, "build xong") < position(lines, "app.worker.runner")


@pytest.mark.parametrize("program", ["app.main:create_app", "app.worker.runner", "run dev"])
def test_ubuntu_is_asked_not_to_kill_the_demo_when_memory_is_short(tmp_path, program):
    lines = start(tmp_path, systemd_run=SYSTEMD_RUN)

    guard = lines[position(lines, program)]
    assert guard.startswith("systemd-run --user --scope")
    assert "ManagedOOMPreference=avoid" in guard


def test_demo_still_starts_on_a_machine_without_a_user_systemd(tmp_path):
    lines = start(tmp_path, systemd_run=None)

    assert position(lines, "app.main:create_app") < position(lines, "app.worker.runner")
