"""`scripts/demo_local.sh start` trên một bản sao repo giả, mọi lệnh ngoài đều là lệnh giả (SH-06).

Nạp model cùng lúc với build giao diện làm máy demo nghẽn bộ nhớ, Ubuntu (systemd-oomd) tắt bớt
chương trình đang mở. Test giữ thứ tự khởi động và cách xin Ubuntu đừng chọn hệ thống demo.

`--public` mở hệ thống ra Internet: test giữ khóa ký phiên riêng của máy và việc không bao giờ đưa
dev server (đọc được mã nguồn trên máy) ra ngoài.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.core.config import DEFAULT_DEV_JWT_SECRET, EXAMPLE_JWT_SECRET

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "demo_local.sh"

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("setsid") is None, reason="script chỉ chạy trên Linux"
)

# Ghi lại lời gọi rồi thoát. `npm run build` chậm hơn hẳn để lộ việc chạy chồng nhau.
STUB = """#!/bin/bash
echo "$(basename "$0") $*" >> "$CALLS"
case "$*" in *app.worker.runner*) echo "địa chỉ GPU $INFERENCE_URL_FILE" >> "$CALLS" ;; esac
case "$*" in *app.main:create_app*) echo "khóa ký $JWT_SECRET" >> "$CALLS" ;; esac
case "$*" in *"run build"*) sleep 0.5; echo "build xong" >> "$CALLS" ;; esac
"""
# Như systemd-run thật với --scope: ghi lại rồi chạy lệnh phía sau "--".
SYSTEMD_RUN = """#!/bin/bash
echo "systemd-run $*" >> "$CALLS"
while [ "$1" != "--" ]; do shift; done
shift
exec "$@"
"""


# Tunnel giả: chưa chạy lúc hỏi `docker ps`, và in địa chỉ trong log như cloudflared.
PUBLIC_URL = "https://thu-nghiem-bien-ban.trycloudflare.com"
DOCKER = f"""#!/bin/bash
echo "docker $*" >> "$CALLS"
if [ "$1" = logs ]; then echo "INF |  {PUBLIC_URL}  |"; fi
"""


def start(
    tmp_path: Path, *args: str, systemd_run: str | None, env: dict[str, str] | None = None
) -> list[str]:
    root, bin_dir, calls = tmp_path / "repo", tmp_path / "bin", tmp_path / "calls.txt"
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIPT, root / "scripts" / SCRIPT.name)
    bin_dir.mkdir(exist_ok=True)
    calls.unlink(missing_ok=True)
    stubs = {name: STUB for name in ("uv", "npm", "curl", "vastai", "python3")} | {"docker": DOCKER}
    stubs["systemd-run"] = systemd_run or "#!/bin/bash\nexit 1\n"
    for name, body in stubs.items():
        (bin_dir / name).write_text(body, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    script_env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "CALLS": str(calls),
        "JWT_SECRET": EXAMPLE_JWT_SECRET,  # như .env chép từ .env.example
        "TUNNEL_DNS_WAIT": "0",
        **(env or {}),
    }
    script = str(root / "scripts" / SCRIPT.name)
    done = subprocess.run(
        ["bash", script, "start", *args],
        env=script_env,
        check=True,
        timeout=30,
        stdout=subprocess.PIPE,
        text=True,
    )
    (tmp_path / "output.txt").write_text(done.stdout, encoding="utf-8")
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


def signing_key(lines: list[str]) -> str:
    return lines[position(lines, "khóa ký ")].removeprefix("khóa ký ")


def test_each_machine_signs_sessions_with_its_own_key_and_keeps_it(tmp_path):
    first = signing_key(start(tmp_path / "a", systemd_run=SYSTEMD_RUN))
    again = signing_key(start(tmp_path / "a", systemd_run=SYSTEMD_RUN))
    other = signing_key(start(tmp_path / "b", systemd_run=SYSTEMD_RUN))

    assert first not in {DEFAULT_DEV_JWT_SECRET, EXAMPLE_JWT_SECRET}
    assert len(first) >= 32
    assert again == first
    assert other != first
    assert (tmp_path / "a/repo/.demo/jwt_secret").stat().st_mode & 0o077 == 0


def test_public_address_serves_the_build_and_is_printed(tmp_path):
    lines = start(tmp_path, "--public", systemd_run=SYSTEMD_RUN)

    tunnel = lines[position(lines, "docker run")]
    assert "--url http://127.0.0.1:5173" in tunnel
    assert position(lines, "build xong") < position(lines, "docker run")
    assert not any("run dev" in line for line in lines)
    web = lines[position(lines, "run preview")]
    assert "--host 127.0.0.1" in web  # chỉ --lan mới mở cổng cho Wi-Fi
    assert PUBLIC_URL in (tmp_path / "output.txt").read_text(encoding="utf-8")


def test_dev_server_is_never_reachable_through_a_public_address_left_open(tmp_path):
    lines = start(tmp_path, systemd_run=SYSTEMD_RUN)

    assert position(lines, "docker stop bien-ban-tunnel") < position(lines, "run dev")


def test_lan_start_does_not_open_a_public_address(tmp_path):
    lines = start(tmp_path, "--lan", systemd_run=SYSTEMD_RUN)

    assert not any("docker run" in line for line in lines)
    assert "--host 0.0.0.0" in lines[position(lines, "run preview")]


def log_in_to_vast(home: Path) -> None:
    key = home / ".config/vastai/vast_api_key"
    key.parent.mkdir(parents=True)
    key.write_text("khóa-giả", encoding="utf-8")


def test_a_machine_logged_in_to_vast_connects_rented_gpus_by_itself(tmp_path):
    log_in_to_vast(tmp_path)
    lines = start(tmp_path, systemd_run=SYSTEMD_RUN, env={"INFERENCE_TOKEN": "x" * 64})

    address_file = tmp_path / "repo/.demo/inference_url"
    assert any(
        line.startswith("python3 ") and line.endswith(f"vast_watch.py {address_file}")
        for line in lines
    )
    assert f"địa chỉ GPU {address_file}" in lines


@pytest.mark.parametrize(
    ("logged_in", "env"),
    [
        (False, {"INFERENCE_TOKEN": "x" * 64}),
        (True, {}),
        (True, {"INFERENCE_TOKEN": "x" * 64, "INFERENCE_URL": "https://dat-tay.example"}),
    ],
)
def test_vast_is_left_alone_without_a_login_or_with_a_fixed_address(tmp_path, logged_in, env):
    if logged_in:
        log_in_to_vast(tmp_path)
    lines = start(tmp_path, systemd_run=SYSTEMD_RUN, env=env)

    assert not any("vast_watch.py" in line for line in lines)
    assert "địa chỉ GPU " in lines
