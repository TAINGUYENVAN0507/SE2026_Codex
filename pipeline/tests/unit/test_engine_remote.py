"""Engine từ xa gọi server thật (http.server trong thread); mọi lỗi đều quay về engine local."""

import json
import logging
import os
import socket
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from meeting_pipeline import engines
from meeting_pipeline.engines import remote
from meeting_pipeline.engines.base import read_wav
from meeting_pipeline.engines.fake import FakeAsr, FakeDiarizer
from meeting_pipeline.engines.remote import RemoteAsr, RemoteConfig, RemoteDiarizer
from meeting_pipeline.errors import ErrorCode, PermanentPipelineError, TransientPipelineError
from meeting_pipeline.inference import wire
from meeting_pipeline.runner import TimeoutPolicy
from meeting_pipeline.schemas import Stage
from meeting_pipeline.stages.asr_post import RawSegment

TOKEN = "t0ken-CANARY-" + "x" * 32
REMOTE = [RawSegment(0.0, 1.0, "từ server")]
LOCAL = [RawSegment(0.0, 1.0, "tại chỗ")]
ASR_BODY = {"model": "faster-whisper:m", "segments": wire.segments_to_json(REMOTE)}


@pytest.fixture
def audio(tmp_path):
    path = tmp_path / "audio.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)
    return read_wav(path)


class Stub:
    """Server giả: `reply(handler)` quyết định trả gì; ghi lại request đã nhận."""

    def __init__(self, reply):
        stub = self
        self.probes = 0
        self.requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if not body:  # request thăm dò: server thật trả 400 khi token đúng
                    stub.probes += 1
                    send(self, {"error": "MISSING_INPUT"}, 400)
                    return
                stub.requests.append((self.path, dict(self.headers), body))
                reply(self)

            def do_GET(self):
                stub.requests.append((self.path, dict(self.headers), b""))
                send(self, ASR_BODY)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


def send(handler, body, status=200, prefix=b"", headers=()):
    data = prefix + (body if isinstance(body, bytes) else json.dumps(body).encode())
    handler.send_response(status)
    for key, value in headers:
        handler.send_header(key, value)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


@pytest.fixture
def stub():
    started = []

    def start(reply):
        started.append(Stub(reply))
        return started[-1]

    yield start
    for s in started:
        s.server.shutdown()
        s.server.server_close()


def remote_asr(url, local=None, **config):
    return RemoteAsr(RemoteConfig(url, TOKEN, **config), lambda: local or FakeAsr(LOCAL))


def test_asr_uses_the_server_and_sends_the_wav_with_the_token(stub, audio):
    server = stub(lambda h: send(h, ASR_BODY))
    engine = remote_asr(server.url + "/")
    progress = []
    assert engine.transcribe(audio, progress.append) == REMOTE
    assert engine.name == "remote:faster-whisper:m"
    assert progress[-1] == 1.0 and progress == sorted(progress)
    [(path, headers, body)] = server.requests
    assert path == "/v1/asr"
    assert headers["Authorization"] == f"Bearer {TOKEN}"
    assert headers["Content-Type"] == "audio/wav"
    assert body == audio.path.read_bytes()


def test_keepalive_whitespace_before_the_json_is_accepted(stub, audio):
    server = stub(lambda h: send(h, ASR_BODY, prefix=b"   "))
    assert remote_asr(server.url).transcribe(audio, lambda v: None) == REMOTE


@pytest.mark.parametrize(
    ("hint", "path"), [(3, "/v1/diarize?num_speakers=3"), (None, "/v1/diarize")]
)
def test_diarizer_uses_the_server_and_passes_the_speaker_hint(stub, audio, hint, path):
    server = stub(lambda h: send(h, {"model": "pyannote/x", "turns": [[0.0, 1.0, "A"]]}))
    engine = RemoteDiarizer(RemoteConfig(server.url, TOKEN), lambda: FakeDiarizer())
    assert engine.turns(audio, hint) == [(0.0, 1.0, "A")]
    assert engine.name == "remote:pyannote/x"
    assert server.requests[0][0] == path


def test_diarizer_falls_back_to_local_with_the_same_hint(stub, audio):
    server = stub(lambda h: send(h, {"error": "disabled"}, 503))
    local = FakeDiarizer([(0.0, 0.5, "L")])
    engine = RemoteDiarizer(RemoteConfig(server.url, TOKEN), lambda: local)
    assert engine.turns(audio, 2) == [(0.0, 0.5, "L")]
    assert (engine.name, local.calls) == ("fake-diarizer", [2])


def reset_midway(handler):
    handler.send_response(200)
    handler.send_header("Content-Length", "1000")
    handler.end_headers()
    handler.wfile.write(b'{"model"')
    handler.wfile.flush()
    handler.connection.shutdown(socket.SHUT_RDWR)


def drip(handler):
    """Server treo nhưng vẫn gửi khoảng trắng: từng lần đọc không quá hạn, tổng thì quá."""
    handler.send_response(200)
    handler.end_headers()
    try:
        for _ in range(100):
            handler.wfile.write(b" ")
            handler.wfile.flush()
            time.sleep(0.05)
    except OSError:
        pass


def stall(handler):
    """Gửi một phần rồi im lặng mà không đóng kết nối (mất mạng, tunnel treo)."""
    handler.send_response(200)
    handler.end_headers()
    time.sleep(0.4)
    handler.wfile.write(b" ")
    handler.wfile.flush()
    time.sleep(3)


FAILURES = {
    "stall": (stall, "TIMEOUT"),
    "500": (lambda h: send(h, {"error": "INTERNAL_ERROR"}, 500), "HTTP_500"),
    "401": (lambda h: send(h, {"error": "unauthorized"}, 401), "HTTP_401"),
    "413": (lambda h: send(h, b"too big", 413), "HTTP_413"),
    "timeout": (lambda h: time.sleep(1), "TIMEOUT"),
    "drip": (drip, "TIMEOUT"),
    "reset": (reset_midway, "CONNECTION_FAILED"),
    "not json": (lambda h: send(h, b"<html>"), "INVALID_RESPONSE"),
    "bad schema": (lambda h: send(h, {"model": "m", "segments": [{}]}), "INVALID_RESPONSE"),
    "no model": (lambda h: send(h, {"segments": []}), "INVALID_RESPONSE"),
    "late error": (lambda h: send(h, {"error": "OUT_OF_MEMORY"}, prefix=b" "), "OUT_OF_MEMORY"),
    "odd late error": (lambda h: send(h, {"error": "nội dung lạ"}), "INVALID_RESPONSE"),
    "302": (lambda h: send(h, b"", 302), "HTTP_302"),
}


@pytest.mark.parametrize("case", FAILURES)
def test_any_remote_failure_runs_the_local_engine(stub, audio, caplog, case):
    reply, reason = FAILURES[case]
    server = stub(reply)
    timeout = 0.5 if reason == "TIMEOUT" else 10
    engine = remote_asr(server.url, timeout_sec=timeout)
    start = time.monotonic()
    assert engine.transcribe(audio, lambda v: None) == LOCAL
    # Hạn 0.5 s tính cho cả request, không phải cho từng lần đọc.
    assert time.monotonic() - start < (0.8 if reason == "TIMEOUT" else 5)
    assert engine.name == "fake-asr"
    [record] = [r for r in caplog.records if getattr(r, "event", "") == "inference_fallback"]
    assert record.error_code == reason
    assert record.levelno == logging.WARNING
    assert TOKEN not in str(vars(record))


def test_server_that_is_off_runs_the_local_engine(audio):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    engine = remote_asr(f"http://127.0.0.1:{port}")
    assert engine.transcribe(audio, lambda v: None) == LOCAL
    assert engine.name == "fake-asr"


def test_progress_never_goes_back_when_falling_back(stub, audio):
    server = stub(lambda h: send(h, {}, 500))
    progress = []
    local = FakeAsr([RawSegment(0.0, 0.1, "a"), RawSegment(0.1, 1.0, "b")])
    remote_asr(server.url, local).transcribe(audio, progress.append)
    assert progress == sorted(progress) and progress[-1] == 1.0


def test_redirect_is_refused_so_the_token_is_not_sent_elsewhere(stub, audio):
    other = stub(lambda h: send(h, ASR_BODY))
    server = stub(lambda h: send(h, b"", 302, headers=[("Location", other.url + "/v1/asr")]))
    assert remote_asr(server.url).transcribe(audio, lambda v: None) == LOCAL
    assert other.requests == []


def test_without_local_fallback_the_job_is_retried(stub, audio):
    server = stub(lambda h: send(h, {}, 500))
    engine = remote_asr(server.url, fallback_local=False)
    with pytest.raises(TransientPipelineError) as info:
        engine.transcribe(audio, lambda v: None)
    assert info.value.code is ErrorCode.MODEL_UNAVAILABLE
    assert "HTTP_500" in info.value.message and TOKEN not in str(info.value)


def test_silent_connection_is_given_up_long_before_the_total_timeout(stub, audio, monkeypatch):
    """Server còn sống gửi khoảng trắng mỗi 15 s; im lặng lâu hơn nhiều là kết nối đã chết."""
    monkeypatch.setattr(remote, "IDLE_SEC", 0.4)
    server = stub(stall)
    start = time.monotonic()
    assert remote_asr(server.url, timeout_sec=60).transcribe(audio, lambda v: None) == LOCAL
    assert time.monotonic() - start < 2


@pytest.fixture
def real_server():
    """Server suy luận thật trên uvicorn: giữ đúng thứ tự trả 401 trước khi đọc hết body."""
    uvicorn = pytest.importorskip("uvicorn")
    from meeting_pipeline.inference.server import create_app

    app = create_app(token=TOKEN, asr=FakeAsr(REMOTE), diarizer=None)
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def long_audio(tmp_path):
    path = tmp_path / "long.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000 * 600)  # 10 phút, 19 MB
    return read_wav(path)


def test_real_server_accepts_a_long_recording(real_server, long_audio):
    engine = remote_asr(real_server)
    assert engine.transcribe(long_audio, lambda v: None) == REMOTE
    assert engine.name == "remote:fake-asr"


def test_wrong_token_is_reported_as_401_even_for_a_long_recording(real_server, long_audio, caplog):
    engine = RemoteAsr(RemoteConfig(real_server, "sai" * 20), lambda: FakeAsr(LOCAL))
    assert engine.transcribe(long_audio, lambda v: None) == LOCAL
    assert [r.error_code for r in caplog.records if hasattr(r, "error_code")] == ["HTTP_401"]


# ------------------------------------------------------------------ cấu hình


@pytest.fixture
def env(monkeypatch):
    for name in ("URL", "TOKEN", "TIMEOUT_SEC", "FALLBACK_LOCAL"):
        monkeypatch.delenv(f"INFERENCE_{name}", raising=False)

    def set_env(**values):
        for name, value in values.items():
            monkeypatch.setenv(f"INFERENCE_{name}", value)

    return set_env


def test_empty_url_means_local(env):
    assert RemoteConfig.from_env() is None
    env(URL="  ")
    assert RemoteConfig.from_env() is None
    assert engines.asr_engine().name.startswith("faster-whisper:")


def test_url_selects_the_remote_engines(env):
    env(URL="https://abc.trycloudflare.com/", TOKEN=TOKEN)
    config = RemoteConfig.from_env()
    assert config == RemoteConfig("https://abc.trycloudflare.com", TOKEN, 900, True)
    assert isinstance(engines.asr_engine(), RemoteAsr)
    assert isinstance(engines.diarize_engine(), RemoteDiarizer)
    env(TIMEOUT_SEC="60", FALLBACK_LOCAL="0")
    assert RemoteConfig.from_env() == RemoteConfig(
        "https://abc.trycloudflare.com", TOKEN, 60, False
    )


@pytest.mark.parametrize(
    "values",
    [
        {"URL": "https://a.example"},
        {"URL": "https://a.example", "TOKEN": "  "},
        {"URL": "file:///etc/passwd", "TOKEN": TOKEN},
        {"URL": "a.example:8100", "TOKEN": TOKEN},
        {"URL": "http://203.0.113.7:8100", "TOKEN": TOKEN},
        {"URL": "http://a.example", "TOKEN": TOKEN},
        {"URL": "https://a.example", "TOKEN": TOKEN, "TIMEOUT_SEC": "abc"},
        {"URL": "https://a.example", "TOKEN": TOKEN, "TIMEOUT_SEC": "0"},
    ],
)
def test_wrong_configuration_is_reported_instead_of_ignored(env, values):
    env(**values)
    with pytest.raises(PermanentPipelineError) as info:
        RemoteConfig.from_env()
    assert info.value.code is ErrorCode.MODEL_UNAVAILABLE
    assert "INFERENCE_" in info.value.message and TOKEN not in info.value.message


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:8100", "http://localhost:8100", "http://192.168.1.5:8100", "http://gpu:1"],
)
def test_plain_http_is_allowed_only_inside_the_local_network(env, url):
    env(URL=url, TOKEN=TOKEN)
    assert RemoteConfig.from_env().url == url


def test_stage_timeout_leaves_room_for_the_local_run_after_a_remote_timeout():
    base = TimeoutPolicy.from_env({})
    remote = TimeoutPolicy.from_env({"INFERENCE_URL": "https://a", "INFERENCE_TIMEOUT_SEC": "600"})
    for stage in Stage:
        extra = 600 if stage in (Stage.ASR, Stage.DIARIZE) else 0
        assert remote.timeout_for(stage, 60) == base.timeout_for(stage, 60) + extra
    default = TimeoutPolicy.from_env({"INFERENCE_URL": "https://a"})
    assert default.timeout_for(Stage.ASR, 60) == base.timeout_for(Stage.ASR, 60) + 900
    assert TimeoutPolicy.from_env({"INFERENCE_URL": " "}) == base


@pytest.mark.parametrize("values", [{}, {"TOKEN": TOKEN, "TIMEOUT_SEC": "abc"}])
def test_wrong_configuration_runs_locally_with_a_reason(env, caplog, values):
    """Dán URL mà quên token: cuộc họp vẫn xử lý được, log cho biết vì sao không dùng server."""
    env(URL="https://a.example", **values)
    assert engines.asr_engine().name.startswith("faster-whisper:")
    assert engines.diarize_engine().name.startswith("pyannote/")
    records = [r for r in caplog.records if getattr(r, "event", "") == "inference_fallback"]
    assert [r.error_code for r in records] == ["CONFIG_INVALID"] * 2
    # run_job đọc cùng biến này để tính timeout: cũng không được làm hỏng job.
    assert TimeoutPolicy.from_env(dict(os.environ)).timeout_for(Stage.ASR, 60) > 0


def test_wrong_configuration_stops_the_job_when_local_fallback_is_off(env):
    env(URL="https://a.example", FALLBACK_LOCAL="0")
    with pytest.raises(PermanentPipelineError):
        engines.asr_engine()


def test_address_file_connects_and_disconnects_without_a_restart(env, tmp_path):
    """Máy thuê có địa chỉ mới mỗi lần: worker đang chạy phải thấy thay đổi ở stage kế tiếp."""
    path = tmp_path / "inference_url"
    env(URL_FILE=str(path), TOKEN=TOKEN)
    assert RemoteConfig.from_env() is None
    path.write_text("https://a.example/\n", encoding="utf-8")
    assert RemoteConfig.from_env().url == "https://a.example"
    path.write_text("https://b.example", encoding="utf-8")
    assert RemoteConfig.from_env().url == "https://b.example"
    path.write_text("", encoding="utf-8")
    assert RemoteConfig.from_env() is None


def test_address_from_the_environment_wins_over_the_file(env, tmp_path):
    path = tmp_path / "inference_url"
    path.write_text("https://file.example", encoding="utf-8")
    env(URL="https://env.example", URL_FILE=str(path), TOKEN=TOKEN)
    assert RemoteConfig.from_env().url == "https://env.example"


def test_stage_timeout_leaves_room_when_a_server_may_appear_later():
    base = TimeoutPolicy.from_env({}).timeout_for(Stage.ASR, 60)
    later = TimeoutPolicy.from_env({"INFERENCE_URL_FILE": "/không/có"}).timeout_for(Stage.ASR, 60)
    assert later == base + 900


class Loads:
    def __init__(self):
        self.loaded = 0

    def warm_up(self):
        self.loaded += 1


@pytest.mark.parametrize("engine", [RemoteAsr, RemoteDiarizer])
@pytest.mark.parametrize(("fallback", "loaded"), [(True, 1), (False, 0)])
def test_warm_up_loads_the_local_model_kept_for_fallback(engine, fallback, loaded):
    """Máy thuê tắt giữa buổi demo: cuộc họp đầu tiên không phải chờ laptop đọc model từ đĩa."""
    local = Loads()
    config = RemoteConfig("https://a.example", TOKEN, fallback_local=fallback)
    engine(config, lambda: local).warm_up()
    assert local.loaded == loaded
