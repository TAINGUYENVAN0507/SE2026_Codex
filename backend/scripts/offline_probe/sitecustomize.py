"""Chỉ nạp qua PYTHONPATH của worker nghiệm thu. Không ghi địa chỉ hay nội dung."""

import atexit
import sys
from pathlib import Path


def observe():
    count = 0

    def audit(event, args):
        nonlocal count
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            count += 1

    def report():
        with Path("/tmp/summary-events").open("a") as f:
            print(count, file=f)

    sys.addaudithook(audit)
    atexit.register(report)


if sys.orig_argv[1:5] == ["-m", "meeting_pipeline", "run-stage", "summarize"]:
    observe()
