"""Đo 20 bản sửa trên cùng cuộc họp qua 4 process API và PostgreSQL riêng (RE-018)."""

import argparse
import json
import math
import os
import platform
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter, sleep

import httpx
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

LOCK_TABLES = {"segments": "meetings", "summary": "summaries", "action-items": "action_items"}


def create_measured_app():
    """Factory chỉ dùng cho phép đo: ghi thời gian SQL lấy khóa, không log nội dung."""
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    from app.main import create_app

    log = Path(os.environ["CONTENTION_LOCK_LOG"]) / f"api-{os.getpid()}.jsonl"
    kind = os.environ.get("CONTENTION_KIND", "segments")
    lock_table = LOCK_TABLES[kind]
    log_lock = threading.Lock()

    def write(event):
        with log_lock, log.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"pid": os.getpid(), **event}) + "\n")

    @event.listens_for(Engine, "before_cursor_execute")
    def before(connection, cursor, statement, parameters, context, executemany):
        if kind == "segments":
            locks_row = "FROM meetings" in statement and "FOR UPDATE" in statement
        else:
            locks_row = statement.startswith(f"UPDATE {lock_table} ")
        if locks_row:
            context.contention_started = perf_counter()

    @event.listens_for(Engine, "after_cursor_execute")
    def after(connection, cursor, statement, parameters, context, executemany):
        started = getattr(context, "contention_started", None)
        if started is not None:
            write({"event": "lock_sql", "elapsed_ms": (perf_counter() - started) * 1000})

    app = create_app()
    write({"event": "api_worker_ready"})
    return app


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank, giữ nguyên quy ước trong JSON để có thể tính lại."""
    return round(sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)], 3)


def main() -> int:
    """Từ chối database có bảng ứng dụng; chỉ tạo dữ liệu tổng hợp, không xóa DB."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kind", choices=LOCK_TABLES, default="segments")
    args = parser.parse_args()
    backend = Path(__file__).resolve().parents[1]
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    from alembic.config import Config

    from alembic import command
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.DATABASE_URL.startswith("postgresql"):
        parser.error("DATABASE_URL phải trỏ PostgreSQL kiểm thử trống")
    engine = create_engine(settings.DATABASE_URL)
    if set(inspect(engine).get_table_names()) - {"alembic_version"}:
        parser.error("Database đã có bảng ứng dụng; hãy dùng database kiểm thử mới")
    cfg = Config(str(backend / "alembic.ini"))
    cfg.attributes["skip_logging_config"] = True
    cfg.set_main_option("script_location", str(backend / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.DATABASE_URL)
    command.upgrade(cfg, "head")
    from app.core.security import create_access_token
    from app.db.models.action_item import ActionItem
    from app.db.models.edit_event import EditEvent
    from app.db.models.meeting import Meeting
    from app.db.models.summary import Summary
    from app.db.models.transcript import Segment
    from app.db.models.user import User

    uid, mid = str(uuid.uuid4()), str(uuid.uuid4())
    resource_ids = [str(uuid.uuid4()) for _ in range(20)]
    with Session(engine) as db:
        db.add(
            User(id=uid, email="contention@example.com", display_name="Đo khóa", password_hash="x")
        )
        db.flush()
        db.add(
            Meeting(id=mid, owner_id=uid, title="Dữ liệu tổng hợp", source="upload", status="ready")
        )
        db.flush()
        if args.kind == "segments":
            db.add_all(
                Segment(
                    id=resource_id,
                    meeting_id=mid,
                    idx=i,
                    start_sec=i,
                    end_sec=i + 1,
                    text="Bản AI tổng hợp",
                    ai_text="Bản AI tổng hợp",
                    version=1,
                )
                for i, resource_id in enumerate(resource_ids)
            )
        elif args.kind == "action-items":
            db.add_all(
                ActionItem(id=resource_id, meeting_id=mid, description="Công việc tổng hợp")
                for resource_id in resource_ids
            )
        else:
            content = {"overview": "Tóm tắt tổng hợp", "key_points": [], "decisions": []}
            db.add(Summary(meeting_id=mid, status="ready", content=content, ai_content=content))
        db.commit()
        postgres = db.scalar(text("SHOW server_version"))
    token = create_access_token(uid)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="contention-") as tmp:
        prom, storage = Path(tmp) / "prom", Path(tmp) / "storage"
        prom.mkdir()
        env = {
            **os.environ,
            "API_WORKERS": "4",
            "API_MAX_INFLIGHT": "20",
            "DB_POOL_SIZE": "20",
            "DB_MAX_OVERFLOW": "0",
            "STORAGE_DIR": str(storage),
            "PROMETHEUS_MULTIPROC_DIR": str(prom),
            "CONTENTION_LOCK_LOG": str(out),
            "CONTENTION_KIND": args.kind,
            "DB_LOCK_TIMEOUT_MS": "5000",
        }
        log = (out / "api.log").open("wb")
        api = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "scripts.measure_segment_contention:create_measured_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "4",
                "--log-level",
                "warning",
                "--no-access-log",
            ],
            cwd=backend,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            start_new_session=os.name != "nt",
        )
        try:
            ready_deadline = perf_counter() + 40
            while perf_counter() < ready_deadline:
                ready = [p for p in out.glob("api-*.jsonl") if "api_worker_ready" in p.read_text()]
                if len(ready) == 4:
                    try:
                        if httpx.get(base + "/health", timeout=1).status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                if api.poll() is not None:
                    raise RuntimeError("API thoát trước khi sẵn sàng; xem api.log")
                sleep(0.05)
            else:
                raise TimeoutError("Bốn process API không sẵn sàng sau 40 giây")
            barrier = threading.Barrier(20)
            stop_monitor = threading.Event()
            wait_samples = []
            monitor_errors = []

            def monitor_lock_waits():
                """Đo khoảng quan sát liên tục thực sự bị PostgreSQL chặn bởi khóa.

                Mẫu đầu/cuối có thể bỏ lỡ hai đầu khoảng chờ; đây là cận dưới,
                được báo cạnh thời gian toàn bộ SQL lấy khóa ở từng request.
                """
                first_seen = {}
                try:
                    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                        while not stop_monitor.is_set():
                            blocked = set(
                                conn.execute(
                                    text(
                                        "SELECT pid, query_start FROM pg_stat_activity "
                                        "WHERE datname = current_database() "
                                        "AND wait_event_type = 'Lock' AND query ILIKE :table "
                                        "AND cardinality(pg_blocking_pids(pid)) > 0"
                                    ),
                                    {"table": f"%{LOCK_TABLES[args.kind]}%"},
                                )
                            )
                            observed = perf_counter()
                            for query_key in blocked:
                                first_seen.setdefault(query_key, observed)
                                wait_samples.append(
                                    {
                                        "pid": query_key.pid,
                                        "observed_wait_ms": round(
                                            (observed - first_seen[query_key]) * 1000, 3
                                        ),
                                    }
                                )
                            first_seen = {
                                pid: start for pid, start in first_seen.items() if pid in blocked
                            }
                            stop_monitor.wait(0.002)
                except Exception as exc:
                    monitor_errors.append(type(exc).__name__)

            def edit(index: int):
                with httpx.Client(
                    base_url=base, cookies={"session_token": token}, timeout=15
                ) as client:
                    barrier.wait(timeout=10)
                    base_path = f"/api/v1/meetings/{mid}"
                    updated = f"Bản sửa tổng hợp {index}"
                    started = perf_counter()
                    if args.kind == "summary":
                        response = client.put(
                            f"{base_path}/summary",
                            json={
                                "version": 1,
                                "content": {"overview": updated, "key_points": [], "decisions": []},
                            },
                        )
                    else:
                        field = "text" if args.kind == "segments" else "description"
                        response = client.patch(
                            f"{base_path}/{args.kind}/{resource_ids[index]}",
                            json={field: updated, "version": 1},
                        )
                    return {
                        "index": index,
                        "status": response.status_code,
                        "error_code": (
                            response.json().get("error", {}).get("code")
                            if response.status_code == 409
                            else None
                        ),
                        "elapsed_ms": round((perf_counter() - started) * 1000, 3),
                    }

            monitor = threading.Thread(target=monitor_lock_waits, daemon=True)
            monitor.start()
            try:
                with ThreadPoolExecutor(20) as pool:
                    futures = [pool.submit(edit, i) for i in range(20)]
                    requests = [future.result(timeout=25) for future in futures]
            finally:
                stop_monitor.set()
                monitor.join(timeout=5)
            assert not monitor.is_alive() and not monitor_errors, monitor_errors
        finally:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(api.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            else:
                os.killpg(api.pid, signal.SIGTERM)
            api.wait(timeout=10)
            log.close()
    rows = [
        json.loads(line)
        for path in out.glob("api-*.jsonl")
        for line in path.read_text().splitlines()
    ]
    locks = [row for row in rows if row["event"] == "lock_sql"]
    model = {"segments": Segment, "summary": Summary, "action-items": ActionItem}[args.kind]
    with Session(engine) as db:
        edits = len(db.scalars(select(EditEvent).where(EditEvent.meeting_id == mid)).all())
        versions = db.scalars(select(model.version).where(model.meeting_id == mid)).all()
    counts = Counter(row["status"] for row in requests)
    expected_ok = 1 if args.kind == "summary" else 20
    expected_conflicts = 20 - expected_ok
    elapsed = [row["elapsed_ms"] for row in requests]
    report = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "postgres": postgres,
        "api_workers": 4,
        "kind": args.kind,
        "clients": 20,
        "meetings": 1,
        "worker_pids": sorted({row["pid"] for row in rows if row["event"] == "api_worker_ready"}),
        "status_counts": {str(code): counts[code] for code in (200, 409, 503, 500)},
        "p50_ms": percentile(elapsed, 0.5),
        "p95_ms": percentile(elapsed, 0.95),
        "percentile_method": "nearest-rank",
        "lock_sql_count": len(locks),
        "max_lock_acquisition_ms": round(max((row["elapsed_ms"] for row in locks), default=0), 3),
        "max_observed_lock_wait_ms": max(
            (row["observed_wait_ms"] for row in wait_samples), default=0
        ),
        "lock_wait_sample_count": len(wait_samples),
        "lock_wait_sampling_scope": (
            "Khoảng wait_event_type=Lock liên tục quan sát được; "
            "cận dưới do lấy mẫu cách ít nhất 2ms"
        ),
        "lock_time_scope": (
            f"{'FOR UPDATE' if args.kind == 'segments' else 'UPDATE'} trên "
            f"{LOCK_TABLES[args.kind]} gồm chờ khóa và round-trip SQL"
        ),
        "edit_events": edits,
        "all_edited_rows_version_2": versions == [2] * expected_ok,
        "requests": requests,
    }
    if args.kind == "segments":
        report["all_segments_version_2"] = report["all_edited_rows_version_2"]
    (out / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / "lock-wait-samples.json").write_text(
        json.dumps(wait_samples, indent=2) + "\n", encoding="utf-8"
    )
    engine.dispose()
    print(json.dumps({k: v for k, v in report.items() if k != "requests"}, ensure_ascii=False))
    return int(
        counts[200] != expected_ok
        or counts[409] != expected_conflicts
        or any(row["status"] == 409 and row["error_code"] != "VERSION_CONFLICT" for row in requests)
        or edits != expected_ok
        or not expected_ok <= len(locks) <= 20
        or not report["all_edited_rows_version_2"]
        or len(report["worker_pids"]) != 4
    )


if __name__ == "__main__":
    raise SystemExit(main())
