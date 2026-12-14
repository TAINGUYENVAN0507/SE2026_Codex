"""Đo trên Compose tạm, dùng image nền đã build từ Dockerfile API của repo."""

import contextlib
import json
import os
import shutil
import subprocess as sp
import sys
import sysconfig
import tempfile
import threading
import uuid
from pathlib import Path

import psycopg

from scripts import compose_samples as monitor
from scripts import load_vt018 as load

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "dec13"
BASE = "http://127.0.0.1:18093"
IMAGE = os.getenv("LOAD_API_IMAGE", "b1312-api:local")


def cmd(*args, **kwargs):
    p = sp.run(args, capture_output=True, text=True, encoding="utf8", errors="replace", **kwargs)
    if p.returncode:
        raise RuntimeError(p.stderr[-900:] + p.stdout[-600:])
    return p.stdout.strip()


def build():
    # Image nền giữ dependency Linux, lấy mã đang kiểm tra từ working tree.
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        for name in ("app", "scripts", "alembic"):
            shutil.copytree(
                ROOT / "backend" / name, d / name, ignore=shutil.ignore_patterns("__pycache__")
            )
        for name in ("httpx", "httpcore", "certifi", "h11"):
            shutil.copytree(
                Path(sysconfig.get_path("purelib")) / name,
                d / "libs" / name,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        (d / "Dockerfile").write_text("""ARG BASE_IMAGE
FROM $BASE_IMAGE
COPY app app
COPY scripts scripts
COPY alembic alembic
COPY libs /app/backend/.venv/lib/python3.12/site-packages
""")
        base_image = os.getenv("LOAD_BASE_IMAGE", "codex1207load-api:latest")
        cmd("docker", "build", "--build-arg", f"BASE_IMAGE={base_image}", "-t", IMAGE, work)


@contextlib.contextmanager
def stack(limit=20, timeout=10, web=False, scenario="ok", upload_mb=None, seed=True):
    scenarios = ("ok", "slow", "summary_disabled", "real")
    if not 1 <= limit <= 20 or scenario not in scenarios or timeout <= 0:
        raise ValueError("Cấu hình ngoài ngân sách thử nghiệm")
    extra = ""
    real = scenario == "real"
    if real or scenario == "summary_disabled":
        extra += '      WORKER_SUMMARIZATION_ENABLED: "false"\n'
    if upload_mb is not None:
        if not isinstance(upload_mb, int) or upload_mb < 1:
            raise ValueError("Giới hạn tải lên phải là số nguyên dương")
        extra += f"      MAX_UPLOAD_MB: {upload_mb}\n"
    isolation = (
        """
networks:
  isolated:
    internal: true
"""
        if real
        else ""
    )
    worker_env = (
        """      PIPELINE_BACKEND: real
      PYTHONPATH: /app/backend/scripts/offline_probe:/app/backend
      LLM_PROVIDER: disabled
      HF_HUB_OFFLINE: "1"
"""
        if real
        else f"      FAKE_SCENARIO: {scenario}\n      FAKE_STAGE_SLEEP_SEC: 2\n"
    )
    project = "load" + uuid.uuid4().hex[:10]
    with tempfile.TemporaryDirectory() as tmp:
        override = Path(tmp) / "test.yml"
        override.write_text(f"""services:
  db:
    container_name: {project}db
    networks: {["default", "isolated"] if real else ["default"]}
    ports: !override ["127.0.0.1:{55495 if real else 55494}:5432"]
  api:
    container_name: {project}api
    image: {IMAGE}
    environment:
      API_MAX_INFLIGHT: {limit}
      API_QUEUE_TIMEOUT_SEC: {timeout}
{extra}    ports: !override ["127.0.0.1:{18095 if real else 18093}:8000"]
  worker:
    container_name: {project}worker
    networks: {["isolated"] if real else ["default"]}
    environment:
{worker_env}    image: {IMAGE}
  web:
    container_name: {project}web
    image: {os.getenv("LOAD_WEB_IMAGE", "se2026-be1209-web:local")}
    ports: !override ["127.0.0.1:18094:8080"]
{isolation}
""")
        compose = [
            "docker",
            "compose",
            "-p",
            project,
            "-f",
            ROOT / "docker-compose.yml",
            "-f",
            override,
        ]
        try:
            cmd(
                *compose,
                "up",
                "--no-build",
                "--wait",
                "--wait-timeout",
                "90",
                "worker",
                *(["web"] if web else []),
            )
            if seed:
                cmd(
                    "docker",
                    "exec",
                    "-i",
                    project + "api",
                    "python",
                    "-m",
                    "app.scripts.create_user",
                    "--email",
                    load.EMAIL,
                    "--name",
                    "Load",
                    input=load.PASSWORD + "\n",
                )
            yield project
        finally:
            cmd(*compose, "down", "--volumes", "--timeout", "2")


def measure(
    project, name, n=40, search=4, inside=False, polls=5, client_procs=None, distinct=False
):
    if client_procs is None:
        client_procs = 4 if n == 247 else 1
    if not 1 <= client_procs <= n:
        raise ValueError("Số process sinh tải phải nằm trong khoảng từ 1 đến số client")
    if not name.isascii() or not name.isalnum():
        raise ValueError("Tên lượt đo chỉ gồm chữ và số ASCII")
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=False)
    end = threading.Event()

    def collect():
        previous = {}
        with (folder / "resources.jsonl").open("w") as f:
            while not end.is_set():
                row = monitor.sample(project, previous)
                previous.update(row["services"])
                print(json.dumps(dict(run_id=name, **row)), file=f, flush=True)

    def pressure():
        with (
            psycopg.connect(
                host="127.0.0.1",
                port=55494,
                user="postgres",
                dbname="meeting_assistant",
                password=cmd("docker", "exec", project + "db", "printenv", "POSTGRES_PASSWORD"),
                autocommit=True,
            ) as conn,
            (folder / "db.jsonl").open("w") as f,
        ):
            while not end.wait(0.05):
                print(json.dumps(monitor.connections(conn, name)), file=f, flush=True)

    threads = [threading.Thread(target=fn) for fn in (collect, pressure)]
    for t in threads:
        t.start()
    try:
        program = (
            [
                "docker",
                "run",
                "--rm",
                "--network",
                project + "_default",
                "-v",
                f"{folder}:/out/{name}",
                IMAGE,
                "python",
            ]
            if inside
            else [sys.executable]
        )
        args = [
            "scripts/load_vt018.py",
            "--base-url",
            "http://api:8000" if inside else BASE,
            "--api-workers",
            "4",
            "--clients",
            str(n),
            "--client-procs",
            str(client_procs),
            "--search",
            str(search),
            "--polls",
            str(polls),
            "--out",
            f"/out/{name}" if inside else str(folder),
        ]
        if distinct:
            args.append("--distinct-audio")
        result = sp.run(program + args, cwd=ROOT / "backend", capture_output=True, timeout=300)
        if not (folder / "summary.json").exists():
            raise RuntimeError(result.stderr.decode(errors="replace")[-1200:])
        s = json.loads((folder / "summary.json").read_text(encoding="utf8"))
        print(name, s["create"], s["errors"], s["server"].get("create"), flush=True)
        end.set()
        for thread in threads:
            thread.join()
        if not all((folder / f).stat().st_size for f in ("resources.jsonl", "db.jsonl")):
            raise RuntimeError("Thiếu mẫu tài nguyên hoặc kết nối")
        return s
    finally:
        end.set()
        for t in threads:
            t.join()


if __name__ == "__main__":
    os.environ["PYTHONUTF8"] = "1"
    if "build" in sys.argv:
        build()
    for name in sys.argv[1:]:
        if name == "build":
            continue
        with stack(limit=12 if "cap" in name else 20) as project:
            measure(
                project,
                name,
                n=247 if "247" in name else 40,
                inside="net" in name,
                search=0 if "plain" in name else 4,
            )
            if "cold" in name:
                measure(project, name + "warm", n=247)
