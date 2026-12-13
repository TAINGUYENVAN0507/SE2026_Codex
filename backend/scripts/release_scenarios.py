"""Kịch bản phục hồi chỉ chạy trong project Compose tạm do release_lab tạo."""

import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from scripts.release_lab import BASE, cmd, load, measure, stack
from scripts.smoke_compose import make_wav_bytes


def login(client):
    response = client.post(
        "/api/v1/auth/login", json={"email": load.EMAIL, "password": load.PASSWORD}
    )
    response.raise_for_status()


def upload(client, title="Load", consent=True, key=None):
    return client.post(
        "/api/v1/meetings",
        data={"title": title, "consent_confirmed": str(consent).lower()},
        headers={"Idempotency-Key": key or str(uuid.uuid4())},
        files={"file": ("sample.wav", make_wav_bytes(3), "audio/wav")},
    )


def start(client):
    response = upload(client)
    response.raise_for_status()
    return "/api/v1/jobs/" + response.json()["job"]["id"]


def wait_job(client, path, target="succeeded", timeout=150):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            res = client.get(path)
            if res.is_success:
                status = res.json()["status"]
                if status == target:
                    return status
                if status in ("failed", "cancelled", "succeeded"):
                    raise RuntimeError(status)
        except httpx.TransportError:
            pass
        time.sleep(0.25)
    raise TimeoutError(target)


def polling():
    with stack(scenario="slow") as project, httpx.Client(base_url=BASE, timeout=30) as client:
        login(client)
        job = start(client)
        wait_job(client, job, "running")
        samples = []
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(measure, project, "parallel", 40, 0, False, 0)
            while not result.done():
                now = time.time()
                try:
                    response = client.get(job)
                    status = response.status_code
                    state = response.json()["status"] if status == 200 else None
                except httpx.HTTPError:
                    status, state = 0, None
                samples.append((now, status, state, time.time() - now))
                time.sleep(0.05)
            summary = result.result()
        lo, hi = summary["upload_window"]
        rows = [(s, state, d) for ts, s, state, d in samples if lo <= ts <= hi]
        if not any(state == "running" for _, state, _ in rows):
            raise RuntimeError("Chưa quan sát job đang chạy trong cửa sổ upload")
        return {
            "poll": load.stats([d for s, _, d in rows if s == 200]),
            "errors": sum(s != 200 for s, _, _ in rows),
            "upload": summary["create"],
            "upload_errors": summary["errors"],
        }


def recovery():
    with stack(limit=10, timeout=1) as project:
        burst = measure(project, "overload", 247, 0, False, 0)
        normal = measure(project, "recovery", 40, 0, False, 0)
        if not burst["error_kinds"].get("create:503") or normal["errors"]:
            raise RuntimeError((burst["error_kinds"], normal["error_kinds"]))
        httpx.get(BASE + "/ready").raise_for_status()

        def completed():
            return int(
                cmd(
                    "docker",
                    "exec",
                    project + "db",
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "meeting_assistant",
                    "-Atc",
                    "select count(*) from jobs where status='succeeded'",
                )
            )

        before = completed()
        time.sleep(5)
        after = completed()
        if before >= after or not normal["pressure"]["pool_acquire"]["n"]:
            raise RuntimeError("Chưa xác nhận worker và pool phục hồi")
        return {
            "rejected": burst["error_kinds"],
            "recovered": normal["create"],
            "completed_delta": after - before,
            "pool": normal["pressure"]["pool_acquire"],
        }


def interruption():
    with stack(scenario="slow") as project, httpx.Client(base_url=BASE) as client:
        login(client)
        path = start(client)
        wait_job(client, path, "running")
        cmd("docker", "stop", "--time", "3", project + "db")
        time.sleep(4)
        cmd("docker", "start", project + "db")
        return {"interrupted": wait_job(client, path), "next": wait_job(client, start(client))}


def privacy():
    with stack(web=True) as project, httpx.Client(base_url="http://127.0.0.1:18094") as client:
        login(client)
        title = "SYNTHETIC_" + uuid.uuid4().hex
        key = str(uuid.uuid4())
        first = upload(client, title, False, key)
        retry = upload(client, title, True, key)
        if (first.status_code, retry.status_code) != (422, 201):
            raise RuntimeError((first.status_code, retry.status_code))
        wait_job(client, "/api/v1/jobs/" + retry.json()["job"]["id"])
        matches = {}
        for role in ("web", "api", "worker"):
            p = subprocess.run(
                ["docker", "logs", project + role],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            if not p.stdout:
                raise RuntimeError("Thiếu log " + role)
            matches[role] = p.stdout.count(title.encode())
        if sum(matches.values()):
            raise RuntimeError(matches)
        return matches
