"""Chạy lặp test khóa trên PostgreSQL riêng và lưu số đếm thật cho VT-018."""

import argparse
import json
import platform
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

LOCK_TESTS = [
    "tests/integration/test_rerun_in_progress_postgres.py::"
    "test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock",
    "tests/integration/test_rerun_in_progress_postgres.py::"
    "test_a_keyed_rerun_keeps_the_meeting_lock_until_its_job_is_committed",
    "tests/integration/test_rerun_in_progress_postgres.py::"
    "test_busy_meeting_lock_returns_503_with_a_bounded_wait",
    "tests/integration/test_rerun_in_progress_postgres.py::"
    "test_key_is_released_if_relocking_after_idempotency_commit_times_out",
    "tests/integration/test_idempotency_payload_postgres.py::"
    "test_concurrent_same_key_with_different_titles_returns_201_and_422",
]


def main() -> int:
    """Dừng khi có lượt lỗi; JSON vẫn giữ mọi lượt đã chạy, không biến skip thành pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("count phải lớn hơn 0")
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    backend = Path(__file__).resolve().parents[1]
    report = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "requested_runs": args.count,
        "tests": LOCK_TESTS,
        "runs": [],
    }
    for index in range(1, args.count + 1):
        xml = out.parent / f"repeat-{index:02d}.xml"
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            f"--junitxml={xml}",
            *LOCK_TESTS,
        ]
        started = time.perf_counter()
        result = subprocess.run(cmd, cwd=backend, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = out.parent / f"repeat-{index:02d}.log"
        log.write_bytes(result.stdout)
        cases = list(ET.parse(xml).iter("testcase")) if xml.exists() else []
        failed = sum(
            case.find("failure") is not None or case.find("error") is not None for case in cases
        )
        skipped = sum(case.find("skipped") is not None for case in cases)
        run = {
            "run": index,
            "elapsed_sec": round(time.perf_counter() - started, 3),
            "exit_code": result.returncode,
            "passed": len(cases) - failed - skipped,
            "failed": failed,
            "skipped_or_xfailed": skipped,
            "log": log.name,
        }
        report["runs"].append(run)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(run), flush=True)
        if result.returncode or skipped or not cases:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
