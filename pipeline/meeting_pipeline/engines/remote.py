"""Engine ASR và diarization chạy trên server suy luận (`inference.server`), có dự phòng tại chỗ.

`engines.asr_engine()` và `diarize_engine()` chọn module này khi có `INFERENCE_URL`:

| Biến | Mặc định |
|---|---|
| `INFERENCE_URL` | rỗng: chạy model tại chỗ |
| `INFERENCE_URL_FILE` | file chứa địa chỉ, đọc lại ở mỗi stage; dùng khi `INFERENCE_URL` rỗng |
| `INFERENCE_TOKEN` | bắt buộc khi có URL |
| `INFERENCE_TIMEOUT_SEC` | `900`, tính cho cả request (gửi audio, chờ, nhận kết quả) |
| `INFERENCE_FALLBACK_LOCAL` | `1`; `0` thì server lỗi là stage lỗi transient, job được retry |

- Server tắt, quá hạn, trả lỗi, trả sai định dạng, hay cấu hình sai (thiếu token) thì log
  `inference_fallback` kèm mã lý do rồi chạy engine local: job không hỏng vì máy thuê đã tắt.
- `name` là `remote:<model>` khi server trả lời, là tên engine local khi dự phòng: artifact cho
  biết transcript được tạo ở đâu.
- Audio cuộc họp đi qua Internet nên URL phải là https; http chỉ nhận trong mạng nội bộ.
- Không theo redirect: token không được gửi sang địa chỉ khác.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any, TypeVar
from urllib.parse import urlsplit

from meeting_pipeline.engines.base import AsrEngine, DiarizeEngine, ProgressFn, WavAudio
from meeting_pipeline.errors import ErrorCode, PermanentPipelineError, TransientPipelineError
from meeting_pipeline.inference import wire
from meeting_pipeline.stages.asr_post import RawSegment

log = logging.getLogger("meeting_pipeline.engines.remote")

DEFAULT_TIMEOUT_SEC = 900.0
CHUNK = 64 * 1024
CONNECT_SEC = 30.0
# Server gửi khoảng trắng mỗi 15 s khi đang tính: im lặng lâu hơn nhiều là kết nối đã chết.
IDLE_SEC = 90.0
# Transcript 60 phút có word timestamp khoảng vài MB; lớn hơn mức này là response hỏng.
MAX_RESPONSE = 64 * 1024 * 1024
# RFC 1918. Không dùng `is_private`: nó còn gồm dải tài liệu và dải dành riêng.
PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)

T = TypeVar("T")


def _config_error(message: str) -> PermanentPipelineError:
    return PermanentPipelineError(ErrorCode.MODEL_UNAVAILABLE, None, message)


def _is_local_host(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        # Tên không có dấu chấm (localhost, service của Compose) chỉ phân giải trong mạng nội bộ.
        return "." not in host or host == "host.docker.internal"
    return address.is_loopback or any(address in network for network in PRIVATE_NETWORKS)


def inference_timeout_sec(env: Mapping[str, str]) -> float:
    raw = (env.get("INFERENCE_TIMEOUT_SEC") or "").strip()
    try:
        value = float(raw) if raw else DEFAULT_TIMEOUT_SEC
    except ValueError:
        value = 0.0
    if not 0 < value <= 24 * 3600:
        raise _config_error("INFERENCE_TIMEOUT_SEC phải là số giây dương")
    return value


def server_url(env: Mapping[str, str]) -> str:
    """Địa chỉ server, rỗng khi chạy tại chỗ. Máy thuê đổi địa chỉ mỗi lần nên có thể nằm trong
    file do `scripts/vast_watch.py` ghi: worker đang chạy thấy ngay, không phải bật lại."""
    url = env.get("INFERENCE_URL", "").strip()
    path = env.get("INFERENCE_URL_FILE", "").strip()
    if not url and path:
        with contextlib.suppress(OSError, UnicodeDecodeError):
            url = Path(path).read_text(encoding="utf-8").strip()
    return url.rstrip("/")


def _fallback_enabled() -> bool:
    return os.environ.get("INFERENCE_FALLBACK_LOCAL", "1").strip() != "0"


@dataclass(frozen=True)
class RemoteConfig:
    url: str
    token: str = field(repr=False)
    timeout_sec: float = DEFAULT_TIMEOUT_SEC
    fallback_local: bool = True

    @classmethod
    def from_env(cls) -> RemoteConfig | None:
        url = server_url(os.environ)
        if not url:
            return None
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise _config_error("INFERENCE_URL phải có dạng https://máy-chủ")
        if parts.scheme == "http" and not _is_local_host(parts.hostname):
            raise _config_error(
                "INFERENCE_URL phải là https khi server nằm ngoài mạng nội bộ: audio và token "
                "không được đi qua Internet ở dạng không mã hóa"
            )
        token = os.environ.get("INFERENCE_TOKEN", "").strip()
        if not token:
            raise _config_error("có INFERENCE_URL nhưng thiếu INFERENCE_TOKEN")
        return cls(
            url=url,
            token=token,
            timeout_sec=inference_timeout_sec(os.environ),
            fallback_local=_fallback_enabled(),
        )


class _RemoteFailed(Exception):
    """Server không cho kết quả dùng được. `reason` là mã ngắn, không có nội dung response."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Connection:
    """Một request tới server, mọi thao tác mạng đều nằm trong hạn chót chung.

    Timeout của socket tính cho từng lần đọc hay ghi nên được đặt lại trước mỗi lần, không quá
    thời gian còn lại và không quá `IDLE_SEC`.
    """

    def __init__(self, config: RemoteConfig, deadline: float) -> None:
        parts = urlsplit(config.url)
        assert parts.hostname is not None
        cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        self._deadline = deadline
        self._conn = cls(parts.hostname, parts.port, timeout=self._limit(CONNECT_SEC))
        self._base = parts.path
        self._token = config.token
        self._conn.connect()
        # `getresponse()` có thể bỏ `conn.sock`; giữ lại để đặt timeout khi đọc body.
        self._sock = self._conn.sock

    def _limit(self, idle: float) -> float:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        return min(idle, remaining)

    def _arm(self) -> None:
        self._sock.settimeout(self._limit(IDLE_SEC))

    def send(self, path: str, body: IO[bytes] | None, size: int) -> http.client.HTTPResponse:
        self._arm()
        self._conn.putrequest("POST", self._base + path)
        self._conn.putheader("Authorization", f"Bearer {self._token}")
        self._conn.putheader("Content-Type", "audio/wav")
        self._conn.putheader("Content-Length", str(size))
        self._conn.putheader("User-Agent", "meeting-pipeline")
        self._conn.endheaders()
        while body is not None and (chunk := body.read(CHUNK)):
            self._arm()
            self._conn.send(chunk)
        self._arm()
        return self._conn.getresponse()

    def read(self, response: http.client.HTTPResponse) -> bytes:
        body = bytearray()
        while not response.isclosed():  # đọc đủ thì http.client tự đóng response và socket
            self._arm()
            body += response.read1(CHUNK)
            if len(body) > MAX_RESPONSE:
                raise _RemoteFailed("INVALID_RESPONSE")
        if response.length:  # read1() không báo khi kết nối đứt trước khi đủ Content-Length
            raise _RemoteFailed("CONNECTION_FAILED")
        return bytes(body)

    def close(self) -> None:
        self._conn.close()


def _post(config: RemoteConfig, path: str, audio: WavAudio, on_sent: Callable[[], None]) -> Any:
    deadline = time.monotonic() + config.timeout_sec
    try:
        # Thăm dò bằng body rỗng: token đúng và model sẵn sàng thì server trả 400. Nhờ vậy 401 hay
        # 503 được báo đúng mã (khi đang gửi file lớn, server đóng kết nối làm mất response) và
        # không gửi audio tới server không dùng được.
        with contextlib.closing(_Connection(config, deadline)) as probe:
            status = probe.send(path, None, 0).status
        if status != 400:
            raise _RemoteFailed(f"HTTP_{status}")
        with (
            audio.path.open("rb") as f,
            contextlib.closing(_Connection(config, deadline)) as conn,
        ):
            response = conn.send(path, f, audio.path.stat().st_size)
            if response.status != 200:  # gồm cả redirect: không theo, token không đi nơi khác
                raise _RemoteFailed(f"HTTP_{response.status}")
            on_sent()
            body = conn.read(response)
        return json.loads(body)
    except TimeoutError:
        raise _RemoteFailed("TIMEOUT") from None
    except (OSError, http.client.HTTPException):
        raise _RemoteFailed("CONNECTION_FAILED") from None
    except ValueError:
        raise _RemoteFailed("INVALID_RESPONSE") from None


def _call(
    config: RemoteConfig,
    path: str,
    audio: WavAudio,
    parse: Callable[[Any], T],
    on_sent: Callable[[], None] = lambda: None,
) -> tuple[str, T]:
    """Gọi server, trả (tên model, kết quả). Mọi lỗi thành `_RemoteFailed`."""
    body = _post(config, path, audio, on_sent)
    model = body.get("model") if isinstance(body, dict) else None
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, str) and re.fullmatch(r"[A-Z_]{1,40}", error):
        raise _RemoteFailed(error)  # lỗi của engine sau khi server đã trả 200 để giữ kết nối
    if not isinstance(model, str) or not 0 < len(model) <= 200:
        raise _RemoteFailed("INVALID_RESPONSE")
    try:
        return f"remote:{model}", parse(body)
    except ValueError:
        raise _RemoteFailed("INVALID_RESPONSE") from None


def _report_failure(config: RemoteConfig, error: _RemoteFailed) -> None:
    """Ghi lý do rồi cho chạy local, hoặc raise transient khi người dùng đã tắt dự phòng."""
    if not config.fallback_local:
        raise TransientPipelineError(
            ErrorCode.MODEL_UNAVAILABLE, None, f"server suy luận lỗi: {error.reason}"
        ) from None
    log.warning(
        "inference_fallback", extra={"event": "inference_fallback", "error_code": error.reason}
    )


def config_or_local() -> RemoteConfig | None:
    """`RemoteConfig.from_env()`, nhưng cấu hình sai thì log và chạy tại chỗ như khi server lỗi."""
    try:
        return RemoteConfig.from_env()
    except PermanentPipelineError as e:
        if not _fallback_enabled():
            raise
        log.warning(
            "inference_fallback: %s",
            e.message,
            extra={"event": "inference_fallback", "error_code": "CONFIG_INVALID"},
        )
        return None


def _warm_up_local(config: RemoteConfig, local: Callable[[], Any]) -> None:
    """Nạp sẵn model dự phòng: server tắt giữa chừng thì không phải chờ đọc model từ đĩa."""
    load = getattr(local(), "warm_up", None) if config.fallback_local else None
    if load is not None:
        load()


class RemoteAsr:
    def __init__(self, config: RemoteConfig, local: Callable[[], AsrEngine]) -> None:
        self.config = config
        self.name = "remote"
        self._local = local

    def warm_up(self) -> None:
        _warm_up_local(self.config, self._local)

    def transcribe(self, audio: WavAudio, progress: ProgressFn) -> list[RawSegment]:
        highest = 0.0

        def forward_only(value: float) -> None:
            nonlocal highest
            highest = max(highest, value)
            progress(highest)

        try:
            self.name, segments = _call(
                self.config,
                "/v1/asr",
                audio,
                lambda body: wire.segments_from_json(body.get("segments")),
                on_sent=lambda: forward_only(0.5),
            )
        except _RemoteFailed as e:
            _report_failure(self.config, e)
            engine = self._local()
            segments = engine.transcribe(audio, forward_only)
            self.name = engine.name
            return segments
        forward_only(1.0)
        return segments


class RemoteDiarizer:
    def __init__(self, config: RemoteConfig, local: Callable[[], DiarizeEngine]) -> None:
        self.config = config
        self.name = "remote"
        self._local = local

    def warm_up(self) -> None:
        _warm_up_local(self.config, self._local)

    def turns(
        self, audio: WavAudio, num_speakers: int | None = None
    ) -> list[tuple[float, float, str]]:
        query = "" if num_speakers is None else f"?num_speakers={int(num_speakers)}"
        try:
            self.name, turns = _call(
                self.config,
                f"/v1/diarize{query}",
                audio,
                lambda body: wire.turns_from_json(body.get("turns")),
            )
        except _RemoteFailed as e:
            _report_failure(self.config, e)
            engine = self._local()
            turns = engine.turns(audio, num_speakers)
            self.name = engine.name
        return turns
