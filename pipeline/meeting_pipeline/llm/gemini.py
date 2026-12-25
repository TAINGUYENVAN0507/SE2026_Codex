"""Provider Gemini API (Google) cho stage summarize.

Cài bằng `uv sync --extra gemini`. Key lấy từ `GEMINI_API_KEY`, không có thì `GOOGLE_API_KEY`
(tạo ở Google AI Studio). Không có key thì `enabled=False` và stage ghi summary `disabled`
(PRIV-16). Chỉ gửi transcript dạng text, không gửi audio. Luôn gọi Gemini Developer API
(`vertexai=False`), kể cả khi máy có biến môi trường của Vertex AI.

| Biến | Mặc định |
|---|---|
| `LLM_MODEL` | `gemini-3.5-flash-lite` (có free tier) |
| `LLM_TIMEOUT_SEC` | `180` cho mỗi lần gọi; model còn dự phòng phía sau dùng một nửa |
| `LLM_MAX_RETRIES` | `2`, chỉ cho model cuối (SDK retry 408, 429, 5xx, timeout, mạng) |
| `LLM_MAX_OUTPUT_TOKENS` | `16000` |
| `LLM_FALLBACK_MODELS` | `gemini-3.1-flash-lite,gemini-3.8-flash`; rỗng = mặc định, `none` = tắt |

Free tier: Google được dùng prompt và response để cải thiện sản phẩm (xem điều khoản Gemini
API). Transcript cuộc họp nhạy cảm thì dùng project trả phí hoặc `LLM_PROVIDER=disabled`.

- Structured output: `response_mime_type="application/json"` và `response_json_schema` lấy từ
  `SummaryDraft`; response được kiểm lại bằng Pydantic.
- Model dự phòng: `LLM_MODEL` lỗi 408, 409, 429, 5xx hoặc lỗi mạng (Google quá tải) thì thử lần
  lượt `LLM_FALLBACK_MODELS`; 404 (model không có) thì bỏ qua model đó. 400, 401, 403, 422 dừng ngay
  vì key và request dùng chung cho mọi model. Log `llm_fallback` chỉ có tên model và mã lỗi.
- Lỗi: 408, 409, 429, mọi 5xx, timeout, lỗi mạng (sau khi SDK đã retry) là transient
  `LLM_UNAVAILABLE`. 429 của free tier có thể là hết quota trong ngày: retry của job sẽ thất bại
  tới khi quota reset (nửa đêm giờ Thái Bình Dương). 400, 422 và lỗi cấu hình (401, 403, 404) là
  permanent `LLM_REQUEST_INVALID`; model chặn vì an toàn, hết `max_output_tokens` hoặc output sai
  schema là permanent `LLM_OUTPUT_INVALID`.
- Không log prompt hay response. Thông điệp lỗi chỉ có mã HTTP, trạng thái và loại lỗi.
"""

from __future__ import annotations

import importlib
import logging
import os
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from meeting_pipeline.errors import (
    ErrorCode,
    PermanentPipelineError,
    TransientPipelineError,
)
from meeting_pipeline.llm.base import SummaryDraft, SummaryRequest, SummaryResult
from meeting_pipeline.schemas import Stage

KEY_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY")

log = logging.getLogger("meeting_pipeline.llm")


DEFAULT_FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemini-3.8-flash")


def _parse_models(value: str | None) -> tuple[str, ...]:
    """Không đặt hoặc rỗng: mặc định; `none`: tắt; còn lại: danh sách cách nhau dấu phẩy."""
    if value is None or not value.strip():
        return DEFAULT_FALLBACK_MODELS
    if value.strip().lower() == "none":
        return ()
    return tuple(dict.fromkeys(m.strip() for m in value.split(",") if m.strip()))


@dataclass(frozen=True)
class GeminiConfig:
    model: str = "gemini-3.5-flash-lite"
    max_output_tokens: int = 16000
    timeout_sec: float = 180.0
    max_retries: int = 2
    fallback_models: tuple[str, ...] = DEFAULT_FALLBACK_MODELS

    def models(self) -> tuple[str, ...]:
        """Thứ tự thử: model chính rồi model dự phòng, bỏ trùng."""
        return tuple(dict.fromkeys((self.model, *self.fallback_models)))

    @classmethod
    def from_env(cls) -> GeminiConfig:
        d = cls()
        return cls(
            # Rỗng (Compose truyền `LLM_MODEL=` khi .env không đặt) cũng dùng mặc định.
            model=os.environ.get("LLM_MODEL") or d.model,
            max_output_tokens=int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", d.max_output_tokens)),
            timeout_sec=float(os.environ.get("LLM_TIMEOUT_SEC", d.timeout_sec)),
            max_retries=int(os.environ.get("LLM_MAX_RETRIES", d.max_retries)),
            fallback_models=_parse_models(os.environ.get("LLM_FALLBACK_MODELS")),
        )


def api_key_from_env() -> str | None:
    for name in KEY_ENV:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def _transient(message: str) -> TransientPipelineError:
    return TransientPipelineError(ErrorCode.LLM_UNAVAILABLE, Stage.SUMMARIZE, message)


def _permanent(code: ErrorCode, message: str) -> PermanentPipelineError:
    return PermanentPipelineError(code, Stage.SUMMARIZE, message)


def _transport_errors() -> tuple[type[BaseException], ...]:
    """Lỗi mạng của httpx và httpx2 (SDK dùng thư viện nào tùy môi trường)."""
    found: list[type[BaseException]] = []
    for module in ("httpx", "httpx2"):
        try:
            mod = importlib.import_module(module)
        except ImportError:
            continue
        found.append(mod.TransportError)
    return tuple(found)


#: finish_reason nghĩa là model chặn nội dung, gọi lại cũng vậy. Lý do khác (STOP, OTHER, ...)
#: thì vẫn đọc output: sai schema hoặc rỗng sẽ thành LLM_OUTPUT_INVALID.
BLOCKED_REASONS = frozenset({"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"})


def _name(value: Any) -> str:
    """Tên của enum SDK (FinishReason.STOP) hoặc chuỗi thô; None thành ''."""
    if value is None:
        return ""
    return str(getattr(value, "value", value))


class GeminiProvider:
    def __init__(self, config: GeminiConfig, client: Any = None, api_key: str | None = None):
        self.config = config
        self.model: str | None = config.model
        self._client = client
        self._api_key = api_key

    @classmethod
    def from_env(cls) -> GeminiProvider:
        return cls(GeminiConfig.from_env(), api_key=api_key_from_env())

    @property
    def enabled(self) -> bool:
        found = self._client is not None or self._api_key is not None
        if not found:
            log.warning("LLM_PROVIDER=gemini nhưng không có GEMINI_API_KEY: summary disabled")
        return found

    def warm_up(self) -> None:
        """Nạp sẵn SDK lúc khởi động. Chỉ tạo client, không gọi mạng."""
        if self.enabled:
            self._get_client()

    def _get_client(self) -> Any:
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self._api_key,
                vertexai=False,
                http_options=types.HttpOptions(
                    timeout=int(self.config.timeout_sec * 1000),  # SDK tính bằng mili giây
                    retry_options=types.HttpRetryOptions(attempts=self.config.max_retries + 1),
                ),
            )
        return self._client

    def summarize(self, request: SummaryRequest) -> SummaryResult:
        from google.genai import errors, types

        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            response_mime_type="application/json",
            response_json_schema=SummaryDraft.model_json_schema(),
            max_output_tokens=self.config.max_output_tokens,
        )
        models = self.config.models()
        last: PermanentPipelineError | TransientPipelineError | None = None
        transient: TransientPipelineError | None = None
        for i, model in enumerate(models):
            if i + 1 < len(models):
                # Còn model dự phòng thì gọi một lần, nửa thời hạn: thử lại ở model đang treo sẽ
                # dùng hết hạn 300 s của stage trước khi kịp chuyển.
                options = types.HttpOptions(
                    timeout=int(self.config.timeout_sec * 1000 / 2),
                    retry_options=types.HttpRetryOptions(attempts=1),
                )
                request_config = config.model_copy(update={"http_options": options})
            else:
                request_config = config
            try:
                response = client.models.generate_content(
                    model=model, contents=request.user, config=request_config
                )
            except errors.APIError as e:
                code = e.code or 0
                if code == 429 or code >= 500 or code in (408, 409):
                    detail = f"{code} {e.status or ''}".rstrip()
                    last = transient = _transient(
                        f"dịch vụ LLM tạm thời không nhận yêu cầu ({detail})"
                    )
                elif code == 404:
                    last = _permanent(
                        ErrorCode.LLM_REQUEST_INVALID,
                        f"yêu cầu tới LLM bị từ chối ({code} {e.status or type(e).__name__})",
                    )
                else:
                    # Model trước đó quá tải thì thử lại job vẫn có ích.
                    raise transient or _permanent(
                        ErrorCode.LLM_REQUEST_INVALID,
                        f"yêu cầu tới LLM bị từ chối ({code} {e.status or type(e).__name__})",
                    ) from None
            except _transport_errors() as e:
                code = 0
                last = transient = _transient(
                    f"không kết nối được dịch vụ LLM ({type(e).__name__})"
                )
            else:
                return SummaryResult(
                    draft=self._draft(response), model=self._served_model(response, model)
                )
            if i + 1 < len(models):
                log.warning(
                    "llm_fallback",
                    extra={
                        "event": "llm_fallback",
                        "from_model": model,
                        "to_model": models[i + 1],
                        "http_status": code,
                    },
                )
        # Có model từng quá tải thì vẫn là lỗi tạm thời: job retry sau, kể cả khi dự phòng sai tên.
        assert last is not None
        raise transient or last

    def _draft(self, response: Any) -> SummaryDraft:
        feedback = getattr(response, "prompt_feedback", None)
        block = _name(getattr(feedback, "block_reason", None))
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            reason = block or "không có candidate"
            raise _permanent(ErrorCode.LLM_OUTPUT_INVALID, f"model từ chối tóm tắt ({reason})")

        finish = _name(candidates[0].finish_reason)
        if finish == "MAX_TOKENS":
            raise _permanent(ErrorCode.LLM_OUTPUT_INVALID, "output vượt max_output_tokens")
        if finish in BLOCKED_REASONS:
            raise _permanent(ErrorCode.LLM_OUTPUT_INVALID, f"model từ chối tóm tắt ({finish})")

        text = self._text(candidates[0])
        if not text:
            raise _permanent(ErrorCode.LLM_OUTPUT_INVALID, "không đọc được output có cấu trúc")
        try:
            return SummaryDraft.model_validate_json(text)
        except ValidationError:
            raise _permanent(
                ErrorCode.LLM_OUTPUT_INVALID, "output có cấu trúc bị cắt hoặc sai schema"
            ) from None

    @staticmethod
    def _text(candidate: Any) -> str:
        # Bỏ phần "thought" (suy nghĩ của model) nếu có, chỉ ghép phần trả lời.
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        return "".join(p.text for p in parts if p.text and not getattr(p, "thought", False))

    def _served_model(self, response: Any, requested: str) -> str:
        # model_version là bản model thật đã trả lời; có thể khác LLM_MODEL khi Google chuyển
        # alias (ví dụ model cũ đã deprecated được định tuyến sang model mới).
        return getattr(response, "model_version", None) or requested
