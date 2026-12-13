"""Kịch bản phục hồi chỉ chạy trong project Compose tạm do release_lab tạo."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from scripts.release_lab import BASE, load, measure, stack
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
