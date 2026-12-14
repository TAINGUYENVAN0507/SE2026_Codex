"""Nghiệm thu ASR thật trên CPU bằng tiếng nói tổng hợp, không ghi nội dung ra log."""

import io
import subprocess
import time
import uuid
import wave

import httpx

from scripts import release_lab as lab
from scripts.release_api import exported, get
from scripts.release_scenarios import login, wait_job


def speech(project: str) -> bytes:
    text = "Hôm nay nhóm kiểm tra phần mềm. Ngày mai chúng ta sẽ họp để xem kết quả. "
    raw = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            project + "worker",
            "espeak-ng",
            "-v",
            "vi",
            "-s",
            "135",
            "--stdin",
            "--stdout",
        ],
        input=(text * 6).encode(),
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    # eSpeak chưa biết độ dài khi ghi stdout. Ghi lại header theo số mẫu thực.
    buf = io.BytesIO()
    with wave.open(io.BytesIO(raw)) as src, wave.open(buf, "wb") as dst:
        dst.setparams(src.getparams())
        dst.writeframes(src.readframes(len(raw)))
    with wave.open(io.BytesIO(buf.getvalue())) as wav:
        seconds = wav.getnframes() / wav.getframerate()
        if seconds < 30:
            raise RuntimeError("Mẫu ngắn hơn 30 giây")
        print("Độ dài mẫu (giây)", round(seconds, 2))
    return buf.getvalue()


def verify_erasure(project, client, path):
    def files():
        return lab.cmd("docker", "exec", project + "api", "find", "appdata", "-type", "f")

    mid = path.split("/")[-1]
    before = files()
    assert f"artifacts/{mid}/" in before and f"audio/{mid}/" in before
    assert client.delete(path).status_code == 204
    for suffix in ("", "/audio", "/transcript", "/export?format=json"):
        assert client.get(path + suffix).status_code == 404
    assert not files()
    sql = "SELECT (SELECT count(*) FROM meetings) + (SELECT count(*) FROM jobs) +"
    sql += " (SELECT count(*) FROM segments)"
    assert (
        lab.cmd(
            "docker",
            "exec",
            project + "db",
            "psql",
            "-U",
            "postgres",
            "-d",
            "meeting_assistant",
            "-Atc",
            sql,
        )
        == "0"
    )


def run():
    if not __debug__:
        raise RuntimeError("Cần bật assert để nghiệm thu")
    with (
        lab.stack(scenario="real") as project,
        httpx.Client(base_url="http://127.0.0.1:18095", timeout=30) as client,
    ):
        login(client)
        audio = speech(project)
        start = time.monotonic()
        payload = (
            client.post(
                "/api/v1/meetings",
                data={"title": "ASR", "consent_confirmed": "true"},
                headers={"Idempotency-Key": str(uuid.uuid4())},
                files={"file": ("sample.wav", audio, "audio/wav")},
            )
            .raise_for_status()
            .json()
        )
        path = "/api/v1/meetings/" + payload["meeting"]["id"]
        wait_job(client, "/api/v1/jobs/" + payload["job"]["id"], timeout=300)
        transcript = get(client, path + "/transcript")
        assert get(client, "/api/v1/config")["llm_enabled"] is False
        summary = get(client, path + "/summary")
        assert summary["status"] == "disabled" and summary["content"] is None
        events = lab.cmd("docker", "exec", project + "worker", "cat", "/tmp/summary-events")
        assert events == "0", events
        print("Số sự kiện mạng Python trong summarize", events)
        segments = transcript["segments"]
        assert transcript["status"] == "ready" and any(s["text"].strip() for s in segments)
        for variant in ("ai_original", "current"):
            data = exported(client, path, variant)
            assert data["summary"] is None
            assert [s["text"] for s in data["segments"]] == [s["text"] for s in segments]
        verify_erasure(project, client, path)
        print(
            "Số đoạn",
            len(segments),
            "Thời gian toàn luồng (giây)",
            round(time.monotonic() - start, 2),
        )


if __name__ == "__main__":
    run()
