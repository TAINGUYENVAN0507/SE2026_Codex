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


def rerun(client: httpx.Client, path: str) -> str:
    response = client.post(path + "/jobs", json={"from_stage": "summarize"})
    return "/api/v1/jobs/" + response.raise_for_status().json()["id"]


def edit(client: httpx.Client, path: str, segment: dict, text: str) -> httpx.Response:
    return client.patch(
        path + "/segments/" + segment["id"], json={"text": text, "version": segment["version"]}
    )


def retry() -> None:
    import psycopg

    with lab.stack() as project, httpx.Client(base_url=lab.BASE, timeout=30) as client:
        login(client)
        path = ready(client)
        original = get(client, path + "/transcript")["segments"][0]
        edit(client, path, original, "Đã sửa trước khi thử lại").raise_for_status()
        before = get(client, path + "/transcript")
        with psycopg.connect(
            host="127.0.0.1",
            port=55494,
            user="postgres",
            dbname="meeting_assistant",
            password=lab.cmd("docker", "exec", project + "db", "printenv", "POSTGRES_PASSWORD"),
        ) as conn:
            row = conn.execute(
                "SELECT id FROM summaries WHERE meeting_id=%s FOR UPDATE",
                (path.split("/")[-1],),
            ).fetchone()
            assert row
            job = rerun(client, path)
            wait_job(client, job, "retry_scheduled", timeout=60)
            assert get(client, job)["error"]["code"] == "SUMMARY_LOCK_TIMEOUT"
        wait_job(client, job)
        result = get(client, job)
        assert result["attempt"] == 2 and result["error"] is None
        assert get(client, path + "/transcript") == before
        assert get(client, path + "/summary")["status"] == "ready"


def conflict(client: httpx.Client, path: str, old: dict, winner: dict) -> None:
    response = edit(client, path, old, "Bản đến muộn")
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "VERSION_CONFLICT"
    current = error["details"]["current"]
    assert current["text"] == winner["text"] and current["version"] == old["version"] + 1
    history = get(client, path + "/edits")
    assert history["total"] == 1
    event = history["items"][0]
    assert event["entity_id"] == old["id"] and event["after"]["text"] == winner["text"]


def contested() -> None:
    with lab.stack(), httpx.Client(base_url=lab.BASE) as client:
        login(client)
        path = ready(client)
        old = get(client, path + "/transcript")["segments"][0]
        winner = edit(client, path, old, "Bản được lưu").raise_for_status().json()
        conflict(client, path, old, winner)
        summary = get(client, path + "/summary")["content"]
        for variant, expected in (("current", winner), ("ai_original", old)):
            data = exported(client, path, variant)
            assert data["segments"][0]["text"] == expected["text"]
            points = data["summary"]["key_points"]
            assert points == summary["key_points"]
            references = {i for p in points for i in p["evidence_segment_ids"]}
            assert references and references <= {s["id"] for s in data["segments"]}


def playback() -> None:
    with lab.stack(web=True) as project, httpx.Client(base_url="http://127.0.0.1:18094") as client:
        login(client)
        path = ready(client)
        url = path + "/audio"
        audio = client.get(url).raise_for_status()
        assert audio.headers["content-type"] == "audio/wav"
        headers = {"Range": "bytes=32-127"}
        seek = client.get(url, headers=headers)
        assert seek.status_code == 206 and seek.content == audio.content[32:128]
        assert seek.headers["content-range"] == f"bytes 32-127/{len(audio.content)}"
        lab.cmd(
            "docker",
            "exec",
            project + "db",
            "psql",
            "-U",
            "postgres",
            "-d",
            "meeting_assistant",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "UPDATE meetings SET retention_until=now()-interval '1 day'",
        )
        lab.cmd("docker", "exec", project + "api", "python", "-m", "app.scripts.cleanup")
        assert client.get(url, headers=headers).status_code == 410
        assert get(client, path + "/transcript")["segments"]


def restore() -> None:
    import subprocess

    # Chỉ chuyển bản sao tổng hợp giữa hai project mới, không ghi bản sao ra đĩa.
    with lab.stack() as source, httpx.Client(base_url=lab.BASE) as client:
        login(client)
        path = ready(client)
        old = get(client, path + "/transcript")["segments"][0]
        edit(client, path, old, "Kiểm tra bản sao").raise_for_status()
        expected = exported(client, path)
        audio = client.get(path + "/audio").raise_for_status().content
        db = subprocess.check_output(
            [
                "docker",
                "exec",
                source + "db",
                "pg_dump",
                "-U",
                "postgres",
                "--data-only",
                "--exclude-table=alembic_version",
                "meeting_assistant",
            ]
        )
        volume = subprocess.check_output(
            [
                "docker",
                "exec",
                source + "api",
                "tar",
                "cf",
                "-",
                "appdata",
            ]
        )
    with lab.stack(seed=False) as target, httpx.Client(base_url=lab.BASE) as client:
        sql = ["psql", "-U", "postgres", "-d", "meeting_assistant", "-v", "ON_ERROR_STOP=1"]
        subprocess.run(
            ["docker", "exec", "-i", target + "db", *sql, "-q", "-1"],
            input=db,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["docker", "exec", "-i", target + "api", "tar", "xf", "-"], input=volume, check=True
        )
        login(client)
        assert exported(client, path) == expected
        assert client.get(path + "/audio").raise_for_status().content == audio
        assert get(client, path + "/edits")["total"] == 1
        mid = path.split("/")[-1]

        def files():
            return lab.cmd("docker", "exec", target + "api", "find", "appdata", "-type", "f")

        assert f"artifacts/{mid}/" in files() and f"audio/{mid}/" in files()
        assert client.delete(path).status_code == 204
        assert not files() and client.get(path).status_code == 404
        tables = (
            "meetings",
            "jobs",
            "summaries",
            "segments",
            "speakers",
            "action_items",
            "edit_events",
            "ai_outputs",
            "idempotency_keys",
            "failed_upload_cleanups",
        )
        query = " UNION ALL ".join(f"SELECT count(*) FROM {table}" for table in tables)
        counts = lab.cmd("docker", "exec", target + "db", *sql, "-Atc", query)
        assert counts.splitlines() == ["0"] * len(tables), counts


def restart() -> None:
    with lab.stack() as project, httpx.Client(base_url=lab.BASE) as client:
        login(client)
        path = ready(client)
        draft = get(client, path + "/transcript")["segments"][0]
        winner = (
            edit(client, path, draft, "Cập nhật trước khi khởi động lại").raise_for_status().json()
        )
        lab.cmd("docker", "restart", project + "api", timeout=60)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                if client.get("/ready", timeout=2).is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.5)
        else:
            raise TimeoutError("API chưa sẵn sàng")
        conflict(client, path, draft, winner)
        assert get(client, path + "/transcript")["segments"][0] == winner


def isolation() -> None:
    with (
        lab.stack() as project,
        httpx.Client(base_url=lab.BASE) as first,
        httpx.Client(base_url=lab.BASE) as second,
    ):
        email = "second@example.invalid"
        lab.cmd(
            "docker",
            "exec",
            "-i",
            project + "api",
            "python",
            "-m",
            "app.scripts.create_user",
            "--email",
            email,
            "--name",
            "Second",
            input=lab.load.PASSWORD + "\n",
        )
        login(first)
        second.post(
            "/api/v1/auth/login", json={"email": email, "password": lab.load.PASSWORD}
        ).raise_for_status()
        a, b = ready(first), ready(second)
        for owner, other, path in ((first, second, a), (second, first, b)):
            job = rerun(owner, path)
            wait_job(owner, job)
            assert exported(owner, path)["segments"]
            assert owner.get(path + "/audio").status_code == 200
            for url in (
                path,
                job,
                path + "/export?format=json",
                path + "/audio",
                path + "/transcript",
            ):
                assert other.get(url).status_code == 404
            assert other.post(path + "/jobs", json={"from_stage": "summarize"}).status_code == 404
            assert other.delete(path).status_code == 404
        before = exported(second, b)
        audio = second.get(b + "/audio").raise_for_status().content
        assert first.delete(a).status_code == 204
        assert first.get(a).status_code == 404
        assert exported(second, b) == before
        assert second.get(b + "/audio").raise_for_status().content == audio
        assert second.delete(b).status_code == 204
