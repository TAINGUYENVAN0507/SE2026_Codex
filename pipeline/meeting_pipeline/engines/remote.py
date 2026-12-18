"""Engine ASR và diarization chạy trên server suy luận (`inference.server`), có dự phòng tại chỗ.

`engines.asr_engine()` và `diarize_engine()` chọn module này khi có `INFERENCE_URL`:

| Biến | Mặc định |
|---|---|
| `INFERENCE_URL` | rỗng: chạy model tại chỗ |
| `INFERENCE_TOKEN` | bắt buộc khi có URL |
| `INFERENCE_TIMEOUT_SEC` | `900`, tính cho cả request (gửi audio, chờ, nhận kết quả) |
| `INFERENCE_FALLBACK_LOCAL` | `1`; `0` thì server lỗi là stage lỗi transient, job được retry |

- Server tắt, quá hạn, trả lỗi hay trả sai định dạng thì log `inference_fallback` kèm mã lý do rồi
  chạy engine local, nên job không hỏng vì máy thuê đã tắt.
- `name` là `remote:<model>` khi server trả lời, là tên engine local khi dự phòng: artifact cho
  biết transcript được tạo ở đâu.
- Audio cuộc họp đi qua Internet nên URL phải là https; http chỉ nhận trong mạng nội bộ.
- Không theo redirect: token không được gửi sang địa chỉ khác.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import IO, Any, TypeVar
from urllib.parse import urlsplit

from meeting_pipeline.engines.base import AsrEngine, DiarizeEngine, ProgressFn, WavAudio
from meeting_pipeline.errors import ErrorCode, PermanentPipelineError, TransientPipelineError
from meeting_pipeline.inference import wire
from meeting_pipeline.stages.asr_post import RawSegment

log = logging.getLogger("meeting_pipeline.engines.remote")

DEFAULT_TIMEOUT_SEC = 900.0
READ_CHUNK = 64 * 1024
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


@dataclass(frozen=True)
class RemoteConfig:
    url: str
    token: str = field(repr=False)
    timeout_sec: float = DEFAULT_TIMEOUT_SEC
    fallback_local: bool = True

    @classmethod
    def from_env(cls) -> RemoteConfig | None:
        url = os.environ.get("INFERENCE_URL", "").strip().rstrip("/")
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
            fallback_local=os.environ.get("INFERENCE_FALLBACK_LOCAL", "1").strip() != "0",
        )


class _RemoteFailed(Exception):
    """Server không cho kết quả dùng được. `reason` là mã ngắn, không có nội dung response."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_opener = urllib.request.build_opener(_NoRedirect)


class _Upload:
    """File audio đang gửi: kiểm hạn chót ở mỗi lần đọc, vì timeout của socket tính từng lần ghi."""

    def __init__(self, file: IO[bytes], deadline: float) -> None:
        self._file = file
        self._deadline = deadline

    def read(self, size: int = -1) -> bytes:
        if time.monotonic() > self._deadline:
            raise TimeoutError
        return self._file.read(size)


def _post(config: RemoteConfig, path: str, audio: WavAudio, on_sent: Callable[[], None]) -> Any:
    deadline = time.monotonic() + config.timeout_sec
    try:
        with audio.path.open("rb") as f:
            request = urllib.request.Request(
                config.url + path,
                data=_Upload(f, deadline),  # type: ignore[arg-type]
                method="POST",
                headers={
                    "Authorization": f"Bearer {config.token}",
                    "Content-Type": "audio/wav",
                    "Content-Length": str(audio.path.stat().st_size),
                    # Cloudflare chặn User-Agent mặc định của urllib.
                    "User-Agent": "meeting-pipeline",
                },
            )
            with _opener.open(request, timeout=config.timeout_sec) as response:
                on_sent()
                body = bytearray()
                while chunk := response.read1(READ_CHUNK):
                    body += chunk
                    if time.monotonic() > deadline:
                        raise TimeoutError
                    if len(body) > MAX_RESPONSE:
                        raise _RemoteFailed("INVALID_RESPONSE")
                missing = response.length
        if missing:  # read1() không báo khi kết nối đứt trước khi đủ Content-Length
            raise _RemoteFailed("CONNECTION_FAILED")
        return json.loads(body)
    except urllib.error.HTTPError as e:
        e.close()
        raise _RemoteFailed(f"HTTP_{e.code}") from None
    except TimeoutError:
        raise _RemoteFailed("TIMEOUT") from None
    except urllib.error.URLError as e:
        timed_out = isinstance(e.reason, TimeoutError)
        raise _RemoteFailed("TIMEOUT" if timed_out else "CONNECTION_FAILED") from None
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


class RemoteAsr:
    def __init__(self, config: RemoteConfig, local: Callable[[], AsrEngine]) -> None:
        self.config = config
        self.name = "remote"
        self._local = local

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
