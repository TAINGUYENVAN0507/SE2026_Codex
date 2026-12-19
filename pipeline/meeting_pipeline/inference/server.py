"""Server suy luận: chạy Whisper và pyannote trên máy có GPU, máy nhà gọi tới qua HTTP.

    INFERENCE_TOKEN=... uv run python -m meeting_pipeline serve-inference --port 8100

Cài bằng `uv sync --extra asr --extra diarize-gpu --extra inference-server`. Hướng dẫn thuê GPU:
`docs/deploy/vast.md`. Client là `engines.remote`.

| Endpoint | Token | Kết quả |
|---|---|---|
| `GET /health` | không | `status` (`loading`, `ok`, `error`), tên model, trạng thái từng engine |
| `POST /v1/asr` | Bearer | body WAV 16 kHz mono → `{"model", "segments"}` |
| `POST /v1/diarize?num_speakers=N` | Bearer | body WAV → `{"model", "turns"}` |

- `INFERENCE_TOKEN` phải dài ít nhất 32 ký tự. `INFERENCE_STAGES` (mặc định `asr,diarize`) chọn
  model cần nạp.
- Lỗi trả `{"error": mã}`. Request chạy lâu hơn `keepalive_sec` thì server gửi 200 cùng khoảng
  trắng để giữ kết nối (Cloudflare ngắt request im lặng quá 100 s), JSON ở cuối; lỗi lúc đó cũng
  nằm trong body.
- Mỗi lúc một request dùng GPU. Audio chỉ nằm ở file tạm, xóa ngay khi xử lý xong; server bị dừng
  giữa chừng thì lần khởi động sau xóa. Log chỉ có tên stage, kích thước, thời gian và mã lỗi
  (PRIV-10).
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import tempfile
import threading
import time
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Annotated, Any

import uvicorn
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from meeting_pipeline.engines.base import AsrEngine, DiarizeEngine, WavAudio, read_wav
from meeting_pipeline.errors import PipelineError, TransientPipelineError
from meeting_pipeline.inference import wire

log = logging.getLogger("meeting_pipeline.inference")

MIN_TOKEN_LENGTH = 32
DEFAULT_MAX_BODY = 250 * 1024 * 1024
DEFAULT_KEEPALIVE_SEC = 15.0
STAGES = ("asr", "diarize")

Work = Callable[[WavAudio], dict[str, Any]]
Result = tuple[int, dict[str, Any]]


def audio_dir() -> Path:
    """Nơi giữ audio đang xử lý; chỉ server này dùng nên khởi động là dọn được hết."""
    return Path(tempfile.gettempdir()) / "meeting-inference"


def _prepare_audio_dir() -> None:
    """Tạo thư mục, xóa audio còn sót khi lần chạy trước bị dừng giữa request."""
    audio_dir().mkdir(mode=0o700, exist_ok=True)
    for path in audio_dir().glob("*.wav"):
        path.unlink(missing_ok=True)


class _Slot:
    """Một engine và trạng thái nạp model của nó."""

    def __init__(self, engine: AsrEngine | DiarizeEngine | None) -> None:
        self.engine = engine
        self.status = "disabled" if engine is None else "loading"

    def warm_up(self) -> None:
        if self.engine is None:
            return
        try:
            warm = getattr(self.engine, "warm_up", None)
            if warm is not None:
                warm()
            self.status = "ok"
        except Exception as e:
            code = e.code.value if isinstance(e, PipelineError) else type(e).__name__
            log.error("không nạp được %s: %s", self.engine.name, code)
            self.status = "error"


def _run(stage: str, path: Path, work: Work, gpu: threading.Lock) -> Result:
    """Chạy engine trong thread. Luôn xóa file tạm, kể cả khi client đã ngắt kết nối."""
    size = path.stat().st_size
    start = time.monotonic()
    try:
        try:
            audio = read_wav(path)
        except PipelineError as e:
            result: Result = (400, {"error": e.code.value})
        else:
            with gpu:
                result = (200, work(audio))
    except TransientPipelineError as e:
        result = (503, {"error": e.code.value})
    except PipelineError as e:
        result = (500, {"error": e.code.value})
    except Exception as e:
        # Chỉ ghi loại lỗi: message của thư viện có thể chứa dữ liệu người dùng.
        log.error("stage %s lỗi không lường trước: %s", stage, type(e).__name__)
        result = (500, {"error": "INTERNAL_ERROR"})
    finally:
        path.unlink(missing_ok=True)
    log.info(
        "stage=%s bytes=%d seconds=%.1f status=%d%s",
        stage,
        size,
        time.monotonic() - start,
        result[0],
        f" error={result[1]['error']}" if "error" in result[1] else "",
    )
    return result


def create_app(
    *,
    token: str,
    asr: AsrEngine | None,
    diarizer: DiarizeEngine | None,
    max_body: int = DEFAULT_MAX_BODY,
    device: str = "",
    keepalive_sec: float = DEFAULT_KEEPALIVE_SEC,
) -> FastAPI:
    _prepare_audio_dir()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    slots = {"asr": _Slot(asr), "diarize": _Slot(diarizer)}
    gpu = threading.Lock()
    expected = f"Bearer {token}".encode()

    def warm_up() -> None:
        for slot in slots.values():
            slot.warm_up()

    threading.Thread(target=warm_up, daemon=True, name="warm-up").start()

    @app.get("/health")
    def health() -> dict[str, Any]:
        engines = {name: slot.status for name, slot in slots.items()}
        statuses = engines.values()
        status = next((s for s in ("loading", "error") if s in statuses), "ok")
        return {
            "status": status,
            **{name: slot.engine.name if slot.engine else None for name, slot in slots.items()},
            "device": device,
            "engines": engines,
        }

    async def receive(request: Request) -> Path | None:
        """Ghi body ra file tạm; quá `max_body` thì bỏ và trả None."""
        fd, name = tempfile.mkstemp(suffix=".wav", dir=audio_dir())
        path = Path(name)
        size = 0
        try:
            with os.fdopen(fd, "wb") as f:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > max_body:
                        break
                    f.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        if size > max_body:
            path.unlink(missing_ok=True)
            return None
        return path

    async def handle(request: Request, stage: str, work: Work) -> Response:
        # Xác thực trước khi đọc body: người lạ không bắt server nhận file lớn.
        given = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(given, expected):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        status = slots[stage].status
        if status != "ok":
            return JSONResponse({"error": status}, status_code=503)
        length = request.headers.get("content-length", "")
        too_large = length.isdigit() and int(length) > max_body
        path = None if too_large else await receive(request)
        if path is None:
            return JSONResponse({"error": "too_large"}, status_code=413)

        task = asyncio.ensure_future(asyncio.to_thread(_run, stage, path, work, gpu))
        done, _ = await asyncio.wait({task}, timeout=keepalive_sec)
        if done:
            code, body = task.result()
            return JSONResponse(body, status_code=code)

        async def body_with_keepalive() -> AsyncIterator[bytes]:
            yield b" "
            while not (await asyncio.wait({task}, timeout=keepalive_sec))[0]:
                yield b" "
            yield JSONResponse(task.result()[1]).body

        return StreamingResponse(body_with_keepalive(), media_type="application/json")

    @app.post("/v1/asr")
    async def run_asr(request: Request) -> Response:
        def work(audio: WavAudio) -> dict[str, Any]:
            assert asr is not None
            segments = asr.transcribe(audio, lambda _value: None)
            return {"model": asr.name, "segments": wire.segments_to_json(segments)}

        return await handle(request, "asr", work)

    @app.post("/v1/diarize")
    async def run_diarize(
        request: Request, num_speakers: Annotated[int | None, Query(ge=1, le=100)] = None
    ) -> Response:
        def work(audio: WavAudio) -> dict[str, Any]:
            assert diarizer is not None
            turns = diarizer.turns(audio, num_speakers)
            return {"model": diarizer.name, "turns": wire.turns_to_json(turns)}

        return await handle(request, "diarize", work)

    return app


def check_token(token: str | None) -> str:
    token = (token or "").strip()
    if len(token) < MIN_TOKEN_LENGTH:
        raise SystemExit(
            f"INFERENCE_TOKEN phải dài ít nhất {MIN_TOKEN_LENGTH} ký tự. "
            "Tạo bằng: openssl rand -hex 32"
        )
    return token


def engines_from_env() -> tuple[AsrEngine | None, DiarizeEngine | None]:
    """Engine chạy tại chỗ theo `INFERENCE_STAGES`, kể cả khi .env có `INFERENCE_URL`."""
    from meeting_pipeline import engines

    raw = os.environ.get("INFERENCE_STAGES") or ",".join(STAGES)
    names = {name.strip() for name in raw.split(",") if name.strip()}
    if not names or names - set(STAGES):
        raise SystemExit(f"INFERENCE_STAGES chỉ nhận: {', '.join(STAGES)}")
    return (
        engines.local_asr_engine() if "asr" in names else None,
        engines.local_diarize_engine() if "diarize" in names else None,
    )


def main(host: str, port: int) -> int:
    token = check_token(os.environ.get("INFERENCE_TOKEN"))
    asr, diarizer = engines_from_env()
    app = create_app(
        token=token, asr=asr, diarizer=diarizer, device=os.environ.get("ASR_DEVICE", "cuda")
    )
    uvicorn.run(app, host=host, port=port, access_log=False, server_header=False)
    return 0
