#!/usr/bin/env python3
"""Tự nối máy demo với GPU đang thuê trên vast.ai (docs/deploy/vast.md).

    scripts/vast_watch.py <file địa chỉ>

Chạy nền, do `scripts/demo_local.sh start` mở. Cứ 30 giây kiểm một lần: có máy đang chạy image suy
luận của nhóm và model đã nạp xong thì ghi địa chỉ vào file, máy tắt hay hỏng thì ghi rỗng. Worker
đọc file này trước mỗi cuộc họp (`INFERENCE_URL_FILE`), nên thuê hay trả máy không phải bật lại gì.

Cần CLI `vastai` đã đăng nhập. Chỉ in giờ và trạng thái nối; không in log hay cấu hình của máy thuê.
"""

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

INTERVAL_SEC = 30
# Image do workflow cd.yml đẩy lên GHCR và Docker Hub. Máy chạy image khác không được nhận audio.
IMAGE = re.compile(r"/(se2026_codex-inference|meeting-inference)(:|@|$)")
ADDRESS = re.compile(r"^INFERENCE_URL=(https://[a-z0-9-]+\.trycloudflare\.com)\s*$", re.MULTILINE)


def vastai(*args: str) -> str | None:
    """Output của `vastai <args>`, None khi lệnh lỗi (mất mạng, khóa sai)."""
    try:
        done = subprocess.run(["vastai", *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def ready(url: str) -> bool:
    """Server trả lời và mọi model đã nạp xong. Thử hai lần để một nhịp mạng chậm không ngắt nối."""
    for _ in range(2):
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=15) as response:
                return json.load(response).get("status") == "ok"
        except (OSError, ValueError):
            time.sleep(1)
    return False


def rented() -> list[int]:
    """Id các máy đang chạy image suy luận, máy thuê sau cùng đứng đầu."""
    try:
        machines = json.loads(vastai("show", "instances", "--raw") or "[]")
    except ValueError:
        return []
    ours = [
        m
        for m in machines
        if m.get("actual_status") == "running" and IMAGE.search(m.get("image_uuid") or "")
    ]
    return [m["id"] for m in sorted(ours, key=lambda m: m.get("start_date") or 0, reverse=True)]


def find_url(current: str) -> str:
    """Địa chỉ dùng được lúc này, rỗng khi không có máy nào."""
    if current and ready(current):
        return current
    for machine in rented():
        # Tunnel mở lại thì log có thêm địa chỉ mới; địa chỉ cuối là địa chỉ đang dùng.
        found = ADDRESS.findall(vastai("logs", str(machine), "--tail", "20000") or "")
        if found and ready(found[-1]):
            return found[-1]
    return ""


def step(path: Path, current: str) -> str:
    url = find_url(current)
    if url != current:
        # Thay cả file một lần: worker không bao giờ đọc phải địa chỉ viết dở.
        part = path.with_name(path.name + ".part")
        part.write_text(url, encoding="utf-8")
        part.replace(path)
        state = "đã nối máy thuê" if url else "không có máy thuê, AI chạy trên máy này"
        print(time.strftime("%H:%M:%S"), state, flush=True)
    return url


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Cách dùng: scripts/vast_watch.py <file địa chỉ>")
    path = Path(sys.argv[1])
    path.write_text("", encoding="utf-8")
    current = ""
    while True:
        current = step(path, current)
        time.sleep(INTERVAL_SEC)


if __name__ == "__main__":
    main()
