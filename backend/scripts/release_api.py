"""Nghiệm thu trên Compose tạm với worker thật chạy pipeline giả lập."""

import time

import httpx

from scripts import release_lab as lab
from scripts.release_scenarios import login, upload, wait_job


def get(client: httpx.Client, path: str) -> dict:
    return client.get(path).raise_for_status().json()


def ready(client: httpx.Client) -> str:
    payload = upload(client).raise_for_status().json()
    path = "/api/v1/meetings/" + payload["meeting"]["id"]
    job = "/api/v1/jobs/" + payload["job"]["id"]
    wait_job(client, job)
    assert get(client, job)["meeting_id"] == payload["meeting"]["id"]
    return path


def exported(client: httpx.Client, path: str, variant: str = "current") -> dict:
    data = get(client, path + "/export?format=json&variant=" + variant)
    assert data["variant"] == variant
    assert data["meeting"]["id"] == path.split("/")[-1]
    return data


def lifecycle() -> None:
    with lab.stack(), httpx.Client(base_url=lab.BASE, timeout=30) as client:
        login(client)
        start = time.monotonic()
        path = ready(client)
        transcript = get(client, path + "/transcript")
        assert transcript["status"] == "ready" and transcript["segments"]
        data = exported(client, path)
        assert [(s["id"], s["text"]) for s in data["segments"]] == [
            (s["id"], s["text"]) for s in transcript["segments"]
        ]
        assert client.delete(path).status_code == 204
        for suffix in ("", "/audio", "/transcript", "/export?format=json"):
            assert client.get(path + suffix).status_code == 404
        print("Vòng đời giả lập (giây)", round(time.monotonic() - start, 3))


def disabled() -> None:
    with lab.stack(scenario="summary_disabled"), httpx.Client(base_url=lab.BASE) as client:
        login(client)
        assert get(client, "/api/v1/config")["llm_enabled"] is False
        path = ready(client)
        summary = get(client, path + "/summary")
        assert summary["status"] == "disabled" and summary["content"] is None
        transcript = get(client, path + "/transcript")
        assert transcript["status"] == "ready" and transcript["segments"]
        for variant in ("ai_original", "current"):
            data = exported(client, path, variant)
            assert data["summary"] is None
            assert [s["text"] for s in data["segments"]] == [
                s["text"] for s in transcript["segments"]
            ]
