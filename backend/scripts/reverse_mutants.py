"""Chạy ma trận gỡ ngược #97 có hạn giờ, giữ nguyên file nguồn sau mỗi mutant (VT-018)."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree

TESTS = [
    "tests/integration/test_rerun_in_progress_postgres.py",
    "tests/integration/test_idempotency_payload_postgres.py",
    "tests/integration/test_meeting_lock_runbook.py",
    "tests/api/test_patch_segment.py",
    "tests/api/test_patch_speaker_and_summary.py",
    "tests/api/test_upload_idempotency_rt07.py",
    "tests/unit/test_admission_control.py",
]


def run_tests(backend: Path, output: Path, label: str, tests: list[str]) -> dict:
    """Hạn 90 giây là hàng rào cuối; hết hạn được ghi TIMEOUT, không tính KILLED."""
    started = perf_counter()
    xml = output.parent / f"{label}.xml"
    with tempfile.TemporaryDirectory(prefix="mutant-") as tmp:
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            f"--basetemp={tmp}/pytest",
            f"--junitxml={xml}",
            *tests,
        ]
        with output.open("wb") as log:
            try:
                result = subprocess.run(
                    command, cwd=backend, stdout=log, stderr=subprocess.STDOUT, timeout=90
                )
                code = result.returncode
            except subprocess.TimeoutExpired:
                return {"status": "TIMEOUT", "elapsed_sec": round(perf_counter() - started, 3)}
    cases = list(ElementTree.parse(xml).iter("testcase")) if xml.exists() else []
    results = {
        f"{case.get('classname')}::{case.get('name')}": "failed"
        if case.find("failure") is not None or case.find("error") is not None
        else "skipped"
        if case.find("skipped") is not None
        else "passed"
        for case in cases
    }
    return {
        "exit_code": code,
        "elapsed_sec": round(perf_counter() - started, 3),
        "results": results,
        "log": output.name,
    }


def main() -> int:
    """Chỉ sửa file target sạch, kiểm digest và phục hồi nguyên byte trong finally."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tests", nargs="+", default=TESTS)
    parser.add_argument("--only", nargs="+", help="Chỉ chạy các ID đã chọn trong spec")
    args = parser.parse_args()
    if not os.environ.get("DATABASE_URL", "").startswith("postgresql"):
        parser.error("DATABASE_URL phải trỏ PostgreSQL kiểm thử riêng")
    backend = Path(__file__).resolve().parents[1]
    mutants = json.loads(args.spec.read_text(encoding="utf-8"))["mutants"]
    if args.only:
        unknown = set(args.only) - {mutant["id"] for mutant in mutants}
        if unknown:
            parser.error(f"ID không có trong spec: {', '.join(sorted(unknown))}")
        mutants = [mutant for mutant in mutants if mutant["id"] in args.only]
    originals = {}
    for mutant in mutants:
        path = (backend / mutant["file"]).resolve()
        if not path.is_relative_to(backend / "app"):
            parser.error("Target phải nằm trong backend/app")
        dirty = subprocess.check_output(["git", "status", "--porcelain", "--", str(path)])
        if dirty.strip():
            parser.error(f"Từ chối sửa target đang có thay đổi: {mutant['file']}")
        data = path.read_bytes()
        if data.decode("utf-8").replace("\r\n", "\n").count(mutant["old"]) != 1:
            parser.error(f"{mutant['id']}: old phải xuất hiện đúng một lần")
        originals[path] = data
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {"tests": args.tests, "deadline_sec": 90, "mutants": []}
    baseline = run_tests(
        backend, args.out.with_name("reverse-baseline.log"), "reverse-baseline", args.tests
    )
    report["baseline"] = baseline
    if baseline.get("exit_code") != 0 or set(baseline.get("results", {}).values()) != {"passed"}:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1
    for mutant in mutants:
        path = backend / mutant["file"]
        original = originals[path]
        assert path.read_bytes() == original
        try:
            path.write_text(
                original.decode("utf-8")
                .replace("\r\n", "\n")
                .replace(mutant["old"], mutant["new"], 1),
                encoding="utf-8",
                newline="",
            )
            run = run_tests(
                backend, args.out.with_name(f"reverse-{mutant['id']}.log"), mutant["id"], args.tests
            )
        finally:
            path.write_bytes(original)
        killed_by = sorted(
            name
            for name, result in run.get("results", {}).items()
            if result == "failed" and baseline["results"].get(name) == "passed"
        )
        status = run.get("status", "KILLED" if killed_by else "SURVIVED")
        entry = {
            "id": mutant["id"],
            "what": mutant["what"],
            "status": status,
            "killed_by": killed_by,
            "sha256_restored": hashlib.sha256(path.read_bytes()).hexdigest(),
            **run,
        }
        report["mutants"].append(entry)
        args.out.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{mutant['id']} {status} {run['elapsed_sec']} s", flush=True)
    return int(any(m["status"] != "KILLED" for m in report["mutants"]))


if __name__ == "__main__":
    raise SystemExit(main())
