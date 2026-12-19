"""Server suy luận: xác thực, giới hạn, lỗi của engine. Engine giả, TestClient không mở cổng."""

import json
import logging
import threading
import time
import wave

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from meeting_pipeline import cli
from meeting_pipeline.engines.fake import FakeAsr, FakeDiarizer
from meeting_pipeline.errors import ErrorCode, PermanentPipelineError, TransientPipelineError
from meeting_pipeline.inference import server, wire
from meeting_pipeline.stages.asr_post import RawSegment

TOKEN = "t0ken-CANARY-" + "x" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
CANARY = "CANARY_TRANSCRIPT_77ab"
SEGMENTS = [RawSegment(0.0, 1.0, CANARY)]


@pytest.fixture
def wav(tmp_path) -> bytes:
    path = tmp_path / "in.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)
    return path.read_bytes()


def make_client(**kwargs) -> TestClient:
    options = {
        "token": TOKEN,
        "asr": FakeAsr(SEGMENTS),
        "diarizer": FakeDiarizer([(0.0, 1.0, "A")]),
    }
    client = TestClient(server.create_app(**(options | kwargs)))
    wait_until(lambda: client.get("/health").json()["status"] != "loading")
    return client


def wait_until(ready, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not ready():
        assert time.monotonic() < deadline, "quá thời gian chờ"
        time.sleep(0.01)


def test_health_needs_no_token_and_names_the_models():
    body = make_client(device="cuda").get("/health").json()
    assert body == {
        "status": "ok",
        "asr": "fake-asr",
        "diarize": "fake-diarizer",
        "device": "cuda",
        "engines": {"asr": "ok", "diarize": "ok"},
    }


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer sai"}, {"Authorization": TOKEN}])
@pytest.mark.parametrize("path", ["/v1/asr", "/v1/diarize"])
def test_missing_or_wrong_token_is_rejected(wav, headers, path):
    res = make_client().post(path, content=wav, headers=headers)
    assert res.status_code == 401
    assert TOKEN not in res.text


def test_asr_returns_the_engine_segments(wav):
    res = make_client().post("/v1/asr", content=wav, headers=AUTH)
    assert res.status_code == 200
    assert res.json()["model"] == "fake-asr"
    assert wire.segments_from_json(res.json()["segments"]) == SEGMENTS


def test_diarize_passes_the_speaker_hint(wav):
    diarizer = FakeDiarizer([(0.0, 1.0, "A")])
    client = make_client(diarizer=diarizer)
    res = client.post("/v1/diarize?num_speakers=3", content=wav, headers=AUTH)
    assert res.status_code == 200
    assert wire.turns_from_json(res.json()["turns"]) == [(0.0, 1.0, "A")]
    client.post("/v1/diarize", content=wav, headers=AUTH)
    assert diarizer.calls == [3, None]


def test_body_that_is_not_a_wav_is_a_client_error():
    res = make_client().post("/v1/asr", content=b"khong phai wav", headers=AUTH)
    assert res.status_code == 400


@pytest.mark.parametrize("chunked", [False, True])
def test_oversized_body_is_rejected(wav, chunked):
    content = iter([wav[:1000], wav[1000:]]) if chunked else wav
    res = make_client(max_body=2000).post("/v1/asr", content=content, headers=AUTH)
    assert res.status_code == 413


def test_disabled_engine_answers_503(wav):
    client = make_client(diarizer=None)
    res = client.post("/v1/diarize", content=wav, headers=AUTH)
    assert (res.status_code, res.json()) == (503, {"error": "disabled"})
    assert client.get("/health").json()["status"] == "ok"


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (TransientPipelineError(ErrorCode.OUT_OF_MEMORY, None, "x"), 503, "OUT_OF_MEMORY"),
        (PermanentPipelineError(ErrorCode.MODEL_UNAVAILABLE, None, "x"), 500, "MODEL_UNAVAILABLE"),
        (RuntimeError(CANARY), 500, "INTERNAL_ERROR"),
    ],
)
def test_engine_errors_become_codes_without_details(wav, error, status, code):
    res = make_client(asr=FakeAsr(error=error)).post("/v1/asr", content=wav, headers=AUTH)
    assert (res.status_code, res.json()) == (status, {"error": code})


class SlowAsr(FakeAsr):
    """ASR chờ tới khi test cho chạy tiếp; ghi lại số request chạy cùng lúc."""

    def __init__(self, **kwargs):
        super().__init__(SEGMENTS, **kwargs)
        self.running = self.max_running = 0
        self.delay = 0.3
        self.guard = threading.Lock()

    def transcribe(self, audio, progress):
        with self.guard:
            self.running += 1
            self.max_running = max(self.max_running, self.running)
        time.sleep(self.delay)
        with self.guard:
            self.running -= 1
        return super().transcribe(audio, progress)


def test_long_request_keeps_the_connection_alive_and_still_returns_json(wav):
    """Cloudflare ngắt request im lặng quá 100 s: server gửi khoảng trắng trong lúc chờ."""
    client = make_client(asr=SlowAsr(), keepalive_sec=0.05)
    res = client.post("/v1/asr", content=wav, headers=AUTH)
    assert res.status_code == 200
    assert res.text.startswith(" ")
    assert wire.segments_from_json(json.loads(res.text)["segments"]) == SEGMENTS


def test_long_request_that_fails_reports_the_code_in_the_body(wav):
    asr = SlowAsr(error=TransientPipelineError(ErrorCode.OUT_OF_MEMORY, None, "x"))
    res = make_client(asr=asr, keepalive_sec=0.05).post("/v1/asr", content=wav, headers=AUTH)
    assert json.loads(res.text) == {"error": "OUT_OF_MEMORY"}


def test_requests_use_the_gpu_one_at_a_time(wav):
    asr = SlowAsr()
    asr.delay = 0.1
    client = make_client(asr=asr)
    codes = []
    threads = [
        threading.Thread(
            target=lambda: codes.append(
                client.post("/v1/asr", content=wav, headers=AUTH).status_code
            )
        )
        for _ in range(3)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes == [200, 200, 200]
    assert asr.max_running == 1


class WarmAsr(FakeAsr):
    def __init__(self, gate=None, fail=False):
        super().__init__(SEGMENTS)
        self.gate = gate
        self.fail = fail

    def warm_up(self):
        if self.gate:
            self.gate.wait(5)
        if self.fail:
            raise PermanentPipelineError(ErrorCode.MODEL_UNAVAILABLE, None, "x")


def test_health_reports_loading_until_the_model_is_ready(wav):
    gate = threading.Event()
    client = TestClient(server.create_app(token=TOKEN, asr=WarmAsr(gate), diarizer=None))
    assert client.get("/health").json()["status"] == "loading"
    res = client.post("/v1/asr", content=wav, headers=AUTH)
    assert (res.status_code, res.json()) == (503, {"error": "loading"})
    gate.set()
    wait_until(lambda: client.get("/health").json()["status"] == "ok")
    assert client.post("/v1/asr", content=wav, headers=AUTH).status_code == 200


def test_one_model_failing_to_load_leaves_the_other_usable(wav):
    client = make_client(asr=WarmAsr(fail=True))
    health = client.get("/health").json()
    assert health["status"] == "error"
    assert health["engines"] == {"asr": "error", "diarize": "ok"}
    assert client.post("/v1/asr", content=wav, headers=AUTH).status_code == 503
    assert client.post("/v1/diarize", content=wav, headers=AUTH).status_code == 200


def test_audio_is_deleted_and_nothing_private_is_logged(wav, tmp_path, monkeypatch, caplog):
    tmp = tmp_path / "server-tmp"
    tmp.mkdir()
    monkeypatch.setattr(server.tempfile, "tempdir", str(tmp))
    caplog.set_level(logging.DEBUG)
    client = make_client()
    client.post("/v1/asr", content=wav, headers=AUTH)
    client.post("/v1/asr", content=b"hong", headers=AUTH)
    make_client(asr=FakeAsr(error=RuntimeError(CANARY))).post("/v1/asr", content=wav, headers=AUTH)
    make_client(max_body=2000).post("/v1/asr", content=wav, headers=AUTH)
    assert list(tmp.rglob("*.wav")) == []
    logs = "\n".join(r.getMessage() + str(r.exc_info or "") for r in caplog.records)
    assert "asr" in logs
    assert CANARY not in logs and TOKEN not in logs


@pytest.mark.parametrize("token", [None, "", "short", "x" * 31, " " * 40])
def test_server_refuses_to_start_without_a_strong_token(token):
    with pytest.raises(SystemExit) as info:
        server.check_token(token)
    assert "INFERENCE_TOKEN" in str(info.value)


def test_strong_token_is_accepted_and_trimmed():
    assert server.check_token("x" * 32 + "\n") == "x" * 32


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, (True, True)), ("asr", (True, False)), (" diarize , asr ", (True, True))],
)
def test_stages_to_serve_come_from_the_environment(monkeypatch, value, expected):
    monkeypatch.delenv("INFERENCE_STAGES", raising=False)
    if value is not None:
        monkeypatch.setenv("INFERENCE_STAGES", value)
    # URL của chính server trong .env không được biến nó thành client gọi ngược lại mình.
    monkeypatch.setenv("INFERENCE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("INFERENCE_TOKEN", TOKEN)
    asr, diarizer = server.engines_from_env()
    assert (asr is not None, diarizer is not None) == expected
    assert asr.name.startswith("faster-whisper:")


def test_unknown_stage_stops_the_server(monkeypatch):
    monkeypatch.setenv("INFERENCE_STAGES", "asr,summarize")
    with pytest.raises(SystemExit, match="INFERENCE_STAGES"):
        server.engines_from_env()


def test_cli_passes_host_and_port(monkeypatch):
    seen = []
    monkeypatch.setattr(server, "main", lambda host, port: seen.append((host, port)) or 0)
    assert cli.main(["serve-inference", "--host", "127.0.0.1", "--port", "8123"]) == 0
    assert cli.main(["serve-inference"]) == 0
    assert seen == [("127.0.0.1", 8123), ("0.0.0.0", 8100)]


def test_audio_left_by_a_killed_server_is_removed_at_the_next_start(tmp_path, monkeypatch):
    """Container bị dừng giữa request thì WAV còn trên đĩa của máy thuê."""
    monkeypatch.setattr(server.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("INFERENCE_TOKEN", TOKEN)
    monkeypatch.setattr(server, "engines_from_env", lambda: (FakeAsr(), None))
    left = []

    def run(app, **kwargs):
        left.append([p.name for p in tmp_path.rglob("*.wav")])
        (server.audio_dir() / "dang-xu-ly.wav").write_bytes(b"x")  # server chết giữa request

    monkeypatch.setattr(server.uvicorn, "run", run)
    (tmp_path / "khac.wav").write_bytes(b"x")  # file không phải của server
    server.main("127.0.0.1", 1)
    server.main("127.0.0.1", 1)
    assert left == [["khac.wav"], ["khac.wav"]]
    assert server.audio_dir().stat().st_mode & 0o077 == 0
