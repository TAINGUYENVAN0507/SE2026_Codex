# syntax=docker/dockerfile:1.7
#
# Image worker (AI-16). Build từ gốc repo:
#
#   docker build -f infra/docker/worker.Dockerfile -t meeting-worker:cpu .
#   docker build -f infra/docker/worker.Dockerfile --build-arg VARIANT=cuda -t meeting-worker:cuda .
#
# Hai venv, mỗi venv dựng từ lock của chính nó:
# - /app/backend/.venv: worker loop (`python -m app.worker.runner`), không có model.
# - /app/pipeline/.venv: extra `asr` (faster-whisper) và `diarize` (bản cpu, torch CPU) hoặc
#   `diarize-gpu` (bản cuda, torch CUDA 12), cùng SDK của LLM tóm tắt (extra `llm` cho Claude,
#   `gemini` cho Gemini; `LLM_PROVIDER` chọn lúc chạy). Worker chạy subprocess của từng stage
#   bằng interpreter này qua `PIPELINE_PYTHON`.
#
# VARIANT=cpu bỏ cuBLAS, cuDNN, NVRTC mà extra `asr` kéo theo trên Linux (image 2.57 GB so với
# 8.38 GB của bản cuda có torch CUDA, đo trên CI ngày 2026-10-29).
# VARIANT=cuda giữ chúng: CTranslate2 nạp thư viện từ wheel `nvidia-*` (`preload_cuda_libs`),
# nên không cần base image CUDA; host chỉ cần driver NVIDIA và nvidia-container-toolkit
# (`docker run --gpus all`). Bản cuda chạy cả ASR lẫn diarization trên GPU: torch CUDA 12.6 dùng
# chung cuDNN 9.10 và cuBLAS 12.6 với CTranslate2 (AI-16).
#
# Model không nằm trong image: tải vào volume `/models` (HF_HOME) bằng
# `python -m meeting_pipeline download-models`, hoặc tự tải ở lần chạy đầu.

FROM python:3.12-slim-bookworm

ARG VARIANT=cpu

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.12

# ffmpeg lấy bản của Debian bookworm (nhận bản vá bảo mật), không ghim version.
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.11.28 /uv /usr/local/bin/uv

WORKDIR /app

# Đối số của `uv sync` theo VARIANT, ghi ra file để 2 lần sync bên dưới dùng chung.
RUN case "$VARIANT" in \
        cpu) printf '%s\n' --extra diarize --no-install-package nvidia-cublas-cu12 \
                --no-install-package nvidia-cudnn-cu12 \
                --no-install-package nvidia-cuda-nvrtc-cu12 > /app/.uv-args ;; \
        cuda) printf '%s\n' --extra diarize-gpu > /app/.uv-args ;; \
        *) echo "VARIANT phải là cpu hoặc cuda, nhận: $VARIANT" >&2; exit 1 ;; \
    esac

# Cài dependency trước, code sau: đổi code không phải cài lại torch và model runtime.
COPY pipeline/pyproject.toml pipeline/uv.lock pipeline/README.md pipeline/
# hadolint ignore=SC2046
RUN --mount=type=cache,target=/root/.cache/uv \
    uv --directory pipeline sync --locked --no-dev --extra asr --extra llm --extra gemini \
        --no-install-project $(cat /app/.uv-args)

COPY backend/pyproject.toml backend/uv.lock backend/README.md backend/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv --directory backend sync --locked --no-dev --no-install-project \
        --no-install-package meeting-pipeline

COPY pipeline/ pipeline/
COPY backend/ backend/
COPY --chmod=0755 infra/docker/worker-entrypoint.sh /usr/local/bin/worker-entrypoint
# hadolint ignore=SC2046
RUN --mount=type=cache,target=/root/.cache/uv \
    uv --directory pipeline sync --locked --no-dev --extra asr --extra llm --extra gemini \
        $(cat /app/.uv-args) \
    && uv --directory backend sync --locked --no-dev

# /models/huggingface/hub có sẵn và thuộc user app: volume gắn vào đó (docker-compose.real.yml)
# nhận quyền này, worker tải model vào được.
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /models/huggingface/hub /app/backend/appdata \
    && chown -R app:app /models /app/backend/appdata

# ASR_DEVICE và ASR_COMPUTE_TYPE do entrypoint đặt theo WORKER_VARIANT nếu chưa có.
ENV PATH="/app/backend/.venv/bin:${PATH}" \
    WORKER_VARIANT=${VARIANT} \
    PIPELINE_PYTHON=/app/pipeline/.venv/bin/python \
    PIPELINE_BACKEND=real \
    DIARIZATION_DEVICE=auto \
    HF_HOME=/models/huggingface

USER app
WORKDIR /app/backend
# /app/backend/appdata: file upload và artifact của job (storage của backend).
VOLUME ["/models", "/app/backend/appdata"]

ENTRYPOINT ["worker-entrypoint"]
CMD ["python", "-m", "app.worker.runner"]
