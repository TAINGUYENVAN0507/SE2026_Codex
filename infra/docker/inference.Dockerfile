# syntax=docker/dockerfile:1.7
#
# Image server suy luận: Whisper và pyannote trên GPU thuê, máy nhà gọi tới qua HTTPS
# (docs/deploy/vast.md). Build từ gốc repo:
#
#   docker build -f infra/docker/inference.Dockerfile -t meeting-inference .
#   docker run --rm --gpus all -e INFERENCE_TOKEN=... -e HF_TOKEN=... meeting-inference
#
# - Whisper large-v3-turbo tải sẵn lúc build, thuê máy xong là chạy được ngay.
# - pyannote là model gated nên KHÔNG nằm trong image: tải lúc khởi động bằng HF_TOKEN.
# - Gipformer (CC BY-NC 4.0) cũng KHÔNG nằm trong image: tải khoảng 75 MB lúc khởi động, không cần
#   token. Không tải được thì chỉ dùng Whisper. ASR_SECOND=none để tắt.
# - Không có secret, database hay dữ liệu cuộc họp trong image.
# - Biến lúc chạy: INFERENCE_TOKEN (bắt buộc, từ 32 ký tự), HF_TOKEN, INFERENCE_STAGES,
#   ASR_SECOND, TUNNEL (1: mở Cloudflare quick tunnel và in URL https ra log), ASR_DEVICE, ASR_COMPUTE_TYPE.

FROM cloudflare/cloudflared:2026.12.0 AS cloudflared

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.12 \
    HF_HOME=/models/huggingface

COPY --from=ghcr.io/astral-sh/uv:0.11.28 /uv /usr/local/bin/uv
COPY --from=cloudflared /usr/local/bin/cloudflared /usr/local/bin/cloudflared

RUN useradd --create-home --uid 10001 app \
    && mkdir -p /models/huggingface \
    && chown -R app:app /models

WORKDIR /app

# Dependency, rồi model, rồi code: đổi code không phải tải lại torch (vài GB) và Whisper (1.6 GB).
COPY pipeline/pyproject.toml pipeline/uv.lock pipeline/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv --directory pipeline sync --locked --no-dev --no-install-project \
        --extra asr --extra diarize-gpu --extra inference-server

ENV ASR_MODEL=large-v3-turbo
USER app
RUN pipeline/.venv/bin/python -c \
    "import os; from faster_whisper.utils import download_model; download_model(os.environ['ASR_MODEL'])"

USER root
COPY pipeline/ pipeline/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv --directory pipeline sync --locked --no-dev \
        --extra asr --extra diarize-gpu --extra inference-server
COPY --chmod=0755 infra/docker/inference-entrypoint.sh /usr/local/bin/inference-entrypoint

ENV PATH="/app/pipeline/.venv/bin:${PATH}" \
    ASR_DEVICE=cuda \
    ASR_COMPUTE_TYPE=int8_float16 \
    DIARIZATION_DEVICE=auto \
    INFERENCE_STAGES=asr,diarize \
    TUNNEL=1

USER app
WORKDIR /app/pipeline
# Model mà server sẽ nạp (WhisperConfig) phải có đủ file trong image, không cần mạng.
RUN python -c "from faster_whisper.utils import download_model; \
    from meeting_pipeline.engines.whisper import WhisperConfig; \
    download_model(WhisperConfig.from_env().model, local_files_only=True)"

EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s CMD \
    ["python", "-c", "import json, urllib.request as u; assert json.load(u.urlopen('http://127.0.0.1:8100/health'))['status'] == 'ok'"]

ENTRYPOINT ["inference-entrypoint"]
