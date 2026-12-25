"""Test provider Gemini bằng HTTP transport giả. Không gọi mạng, không cần key."""

import json

import httpx
import pytest
from google import genai
from google.genai import types

from meeting_pipeline import llm
from meeting_pipeline.errors import (
    ErrorCode,
    PermanentPipelineError,
    TransientPipelineError,
)
from meeting_pipeline.llm.base import SummaryRequest
from meeting_pipeline.llm.gemini import KEY_ENV, GeminiConfig, GeminiProvider
from meeting_pipeline.schemas import Stage

CANARY = "CANARY_TRANSCRIPT_7f3a"
REQUEST = SummaryRequest(
    system="Bạn viết biên bản.",
    user=f"<transcript>\n[0] (00:00:00) Speaker 1: {CANARY}\n</transcript>",
    prompt_version="summary-v1",
)
DRAFT = {
    "overview": "Nhóm chốt phạm vi sprint.",
    "key_points": [{"text": "Ý chính", "evidence": [0]}],
    "decisions": [],
    "action_items": [
        {
            "description": "Làm API",
            "assignee_name": None,
            "due_date_text": None,
            "due_date": None,
            "evidence": [0],
        }
    ],
}
DRAFT_JSON = json.dumps(DRAFT, ensure_ascii=False)


def response(text=DRAFT_JSON, finish="STOP", model="gemini-3.5-flash-lite-001", parts=None):
    body = {
        "candidates": [
            {
                "content": {"role": "model", "parts": parts or [{"text": text}]},
                "finishReason": finish,
            }
        ],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 20},
    }
    if model is not None:
        body["modelVersion"] = model
    return body


def api_error(code: int, status: str) -> dict:
    return {"error": {"code": code, "message": "x", "status": status}}


def provider(status=200, body=None, error=None, captured=None, config=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if captured is not None:
            captured.append(request)
        if error is not None:
            raise error
        return httpx.Response(status, json=body if body is not None else response())

    # Không đặt retry_options: SDK không retry, mỗi test đúng một request.
    client = genai.Client(
        api_key="test-key",
        vertexai=False,
        http_options=types.HttpOptions(
            httpx_client=httpx.Client(transport=httpx.MockTransport(handler))
        ),
    )
    return GeminiProvider(config or GeminiConfig(), client=client)


def test_request_shape_and_parsed_result():
    captured = []
    result = provider(captured=captured).summarize(REQUEST)
    assert result.draft.overview == "Nhóm chốt phạm vi sprint."
    assert result.draft.action_items[0].evidence == [0]

    [sent] = captured
    assert sent.url.path.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert sent.headers["x-goog-api-key"] == "test-key"
    body = json.loads(sent.content)
    assert body["contents"] == [{"role": "user", "parts": [{"text": REQUEST.user}]}]
    assert body["systemInstruction"]["parts"] == [{"text": REQUEST.system}]
    generation = body["generationConfig"]
    assert generation["responseMimeType"] == "application/json"
    assert generation["maxOutputTokens"] == 16000
    schema = generation["responseJsonSchema"]
    assert set(schema["required"]) == {"overview", "key_points", "decisions", "action_items"}


def test_model_from_config_is_sent():
    captured = []
    provider(captured=captured, config=GeminiConfig(model="gemini-3.8-flash")).summarize(REQUEST)
    assert captured[0].url.path.endswith("/models/gemini-3.8-flash:generateContent")


def test_served_model_version_is_recorded():
    result = provider(body=response(model="gemini-3.5-flash-lite-002")).summarize(REQUEST)
    assert result.model == "gemini-3.5-flash-lite-002"


def test_requested_model_is_recorded_when_response_has_no_version():
    assert provider(body=response(model=None)).summarize(REQUEST).model == "gemini-3.5-flash-lite"


def test_thought_parts_are_ignored():
    parts = [{"text": "đang nghĩ...", "thought": True}, {"text": DRAFT_JSON}]
    result = provider(body=response(parts=parts)).summarize(REQUEST)
    assert result.draft.overview == DRAFT["overview"]


@pytest.mark.parametrize(
    ("status", "name"),
    [
        (429, "RESOURCE_EXHAUSTED"),
        (500, "INTERNAL"),
        (503, "UNAVAILABLE"),
        (504, "DEADLINE_EXCEEDED"),
        (408, "DEADLINE_EXCEEDED"),
    ],
)
def test_retryable_http_errors_are_transient(status, name):
    with pytest.raises(TransientPipelineError) as exc:
        provider(status=status, body=api_error(status, name)).summarize(REQUEST)
    assert (exc.value.code, exc.value.stage) == (ErrorCode.LLM_UNAVAILABLE, Stage.SUMMARIZE)
    assert str(status) in exc.value.message


@pytest.mark.parametrize(
    "error", [httpx.ConnectError("down"), httpx.ReadTimeout("slow"), httpx.ReadError("reset")]
)
def test_network_errors_are_transient(error):
    with pytest.raises(TransientPipelineError) as exc:
        provider(error=error).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_UNAVAILABLE


@pytest.mark.parametrize(
    ("status", "name"),
    [
        (400, "INVALID_ARGUMENT"),
        (401, "UNAUTHENTICATED"),
        (403, "PERMISSION_DENIED"),
        (404, "NOT_FOUND"),
    ],
)
def test_request_and_config_errors_are_permanent(status, name):
    with pytest.raises(PermanentPipelineError) as exc:
        provider(status=status, body=api_error(status, name)).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_REQUEST_INVALID
    assert str(status) in exc.value.message and name in exc.value.message


@pytest.mark.parametrize("finish", ["SAFETY", "PROHIBITED_CONTENT", "RECITATION"])
def test_blocked_output_is_permanent_and_names_the_reason_only(finish):
    with pytest.raises(PermanentPipelineError) as exc:
        provider(body=response(finish=finish)).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_OUTPUT_INVALID
    assert finish in exc.value.message


def test_blocked_prompt_without_candidates_is_permanent():
    body = {"promptFeedback": {"blockReason": "SAFETY"}}
    with pytest.raises(PermanentPipelineError) as exc:
        provider(body=body).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_OUTPUT_INVALID
    assert "SAFETY" in exc.value.message


def test_max_tokens_is_invalid_output():
    with pytest.raises(PermanentPipelineError) as exc:
        provider(body=response(text='{"overview": "cắt', finish="MAX_TOKENS")).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_OUTPUT_INVALID
    assert "max_output_tokens" in exc.value.message


@pytest.mark.parametrize("text", ['{"overview": "thiếu trường"}', "không phải JSON", ""])
def test_output_outside_the_schema_is_invalid(text):
    with pytest.raises(PermanentPipelineError) as exc:
        provider(body=response(text=text)).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_OUTPUT_INVALID


def test_errors_never_contain_the_transcript():
    bodies = (
        {"status": 400, "body": api_error(400, "INVALID_ARGUMENT")},
        {"status": 429, "body": api_error(429, "RESOURCE_EXHAUSTED")},
        {"error": httpx.ConnectError("down")},
        {"body": response(text=f'{{"overview": "{CANARY}"}}')},
    )
    for kwargs in bodies:
        with pytest.raises((PermanentPipelineError, TransientPipelineError)) as exc:
            provider(**kwargs).summarize(REQUEST)
        assert CANARY not in str(exc.value)


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("LLM_TIMEOUT_SEC", "60")
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "8000")
    assert GeminiConfig.from_env() == GeminiConfig(
        model="gemini-3.8-flash", max_output_tokens=8000, timeout_sec=60.0, max_retries=4
    )


def test_blank_model_uses_the_default(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "")
    assert GeminiConfig.from_env().model == "gemini-3.5-flash-lite"


@pytest.fixture
def no_key(monkeypatch):
    for var in KEY_ENV:
        monkeypatch.delenv(var, raising=False)


def test_priv16_disabled_without_key(no_key, caplog):
    p = GeminiProvider.from_env()
    assert p.enabled is False
    assert "GEMINI_API_KEY" in caplog.text


def test_blank_key_counts_as_missing(no_key, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    assert GeminiProvider.from_env().enabled is False


@pytest.mark.parametrize("var", KEY_ENV)
def test_enabled_with_key_from_env(no_key, monkeypatch, var):
    monkeypatch.setenv(var, "test-key")
    assert GeminiProvider.from_env().enabled


def test_gemini_key_wins_over_google_key(no_key, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "google-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    assert GeminiProvider.from_env()._api_key == "gemini-key"


def test_real_client_uses_developer_api_with_timeout_and_retries(no_key, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    p = GeminiProvider(GeminiConfig(timeout_sec=30, max_retries=2), api_key="test-key")
    api = p._get_client()._api_client
    assert api.vertexai is False
    assert api._http_options.timeout == 30000
    assert api._http_options.retry_options.attempts == 3


def test_warm_up_creates_the_client_without_a_request(no_key, monkeypatch):
    """Nạp sẵn SDK lúc khởi động; client đó được dùng lại cho lần tóm tắt đầu tiên."""
    p = GeminiProvider.from_env()
    p.warm_up()
    assert p._client is None
    monkeypatch.setenv("GEMINI_API_KEY", "real-key")
    p = GeminiProvider.from_env()
    p.warm_up()
    assert p._client is not None


def test_selected_by_llm_provider(no_key, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    p = llm.provider()
    assert isinstance(p, GeminiProvider)
    assert (p.enabled, p.model) == (False, "gemini-3.5-flash-lite")


# ---------------------------------------------------------------- model dự phòng


def chain_provider(replies: dict, captured: list, config=None):
    """Provider có transport trả lời theo model trong URL: replies[model] = (status, body)."""

    def handler(request: httpx.Request) -> httpx.Response:
        model = request.url.path.rsplit("/models/", 1)[1].split(":")[0]
        captured.append(model)
        status, body = replies[model]
        return httpx.Response(status, json=body)

    client = genai.Client(
        api_key="test-key",
        vertexai=False,
        http_options=types.HttpOptions(
            httpx_client=httpx.Client(transport=httpx.MockTransport(handler))
        ),
    )
    return GeminiProvider(config or GeminiConfig(), client=client)


CHAIN = GeminiConfig(model="m-main", fallback_models=("m-two", "m-three"))


def test_fallback_on_503_uses_next_model(caplog):
    called = []
    replies = {
        "m-main": (503, api_error(503, "UNAVAILABLE")),
        "m-two": (200, response(model="m-two-001")),
    }
    with caplog.at_level("WARNING", logger="meeting_pipeline.llm"):
        result = chain_provider(replies, called, CHAIN).summarize(REQUEST)
    assert result.model == "m-two-001"
    assert called == ["m-main", "m-two"]
    assert "llm_fallback" in caplog.text and CANARY not in caplog.text


def test_fallback_skips_404_model():
    called = []
    replies = {
        "m-main": (429, api_error(429, "RESOURCE_EXHAUSTED")),
        "m-two": (404, api_error(404, "NOT_FOUND")),
        "m-three": (200, response(model="m-three")),
    }
    assert chain_provider(replies, called, CHAIN).summarize(REQUEST).model == "m-three"
    assert called == ["m-main", "m-two", "m-three"]


@pytest.mark.parametrize(("status", "name"), [(401, "UNAUTHENTICATED"), (403, "PERMISSION_DENIED")])
def test_key_errors_stop_without_fallback(status, name):
    called = []
    replies = {"m-main": (status, api_error(status, name))}
    with pytest.raises(PermanentPipelineError):
        chain_provider(replies, called, CHAIN).summarize(REQUEST)
    assert called == ["m-main"]


def test_all_models_unavailable_is_transient():
    called = []
    replies = {m: (503, api_error(503, "UNAVAILABLE")) for m in ("m-main", "m-two", "m-three")}
    with pytest.raises(TransientPipelineError) as exc:
        chain_provider(replies, called, CHAIN).summarize(REQUEST)
    assert exc.value.code is ErrorCode.LLM_UNAVAILABLE
    assert called == ["m-main", "m-two", "m-three"]


def test_models_order_skips_duplicates():
    config = GeminiConfig(model="a", fallback_models=("b", "a", "c", "b"))
    assert config.models() == ("a", "b", "c")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ("gemini-3.1-flash-lite", "gemini-3.8-flash")),
        ("", ("gemini-3.1-flash-lite", "gemini-3.8-flash")),
        ("none", ()),
        (" a, b,,a ", ("a", "b")),
    ],
)
def test_fallback_models_from_env(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("LLM_FALLBACK_MODELS", raising=False)
    else:
        monkeypatch.setenv("LLM_FALLBACK_MODELS", value)
    assert GeminiConfig.from_env().fallback_models == expected


def test_overload_then_missing_fallbacks_stays_transient():
    """Model chính quá tải, dự phòng sai tên: job vẫn được retry, không thành lỗi vĩnh viễn."""
    called = []
    replies = {
        "m-main": (503, api_error(503, "UNAVAILABLE")),
        "m-two": (404, api_error(404, "NOT_FOUND")),
        "m-three": (404, api_error(404, "NOT_FOUND")),
    }
    with pytest.raises(TransientPipelineError):
        chain_provider(replies, called, CHAIN).summarize(REQUEST)


def test_model_with_a_successor_is_tried_once_so_the_stage_has_time_to_switch():
    """SDK thử lại 3 lần × 180 s sẽ vượt hạn 300 s của stage trước khi tới model dự phòng."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        model = request.url.path.rsplit("/models/", 1)[1].split(":")[0]
        calls.append((model, request.extensions["timeout"]["read"]))
        return httpx.Response(503, json=api_error(503, "UNAVAILABLE"))

    client = genai.Client(
        api_key="test-key",
        vertexai=False,
        http_options=types.HttpOptions(
            timeout=180_000,
            httpx_client=httpx.Client(transport=httpx.MockTransport(handler)),
            retry_options=types.HttpRetryOptions(attempts=3, initial_delay=0.001, max_delay=0.001),
        ),
    )
    config = GeminiConfig(model="a", fallback_models=("b",), timeout_sec=180, max_retries=2)
    with pytest.raises(TransientPipelineError):
        GeminiProvider(config, client=client).summarize(REQUEST)
    assert calls == [("a", 90), ("b", 180), ("b", 180), ("b", 180)]


def test_overload_then_rejected_fallback_stays_transient():
    """Model chính quá tải, model dự phòng từ chối request: job vẫn được thử lại với model chính."""
    replies = {
        "m-main": (503, api_error(503, "UNAVAILABLE")),
        "m-two": (400, api_error(400, "INVALID_ARGUMENT")),
    }
    called = []
    with pytest.raises(TransientPipelineError):
        chain_provider(replies, called, CHAIN).summarize(REQUEST)
    assert called == ["m-main", "m-two"]
