"""Tải trước và kiểm tra model của pipeline (AI-16).

    uv run python -m meeting_pipeline download-models           # tải vào cache (HF_HOME)
    uv run python -m meeting_pipeline download-models --check   # chỉ kiểm cache, không tải
    uv run python -m meeting_pipeline download-models --only asr   # model ASR, không cần token

- ASR: model faster-whisper theo `ASR_MODEL`, repo công khai, không cần token.
- ASR thứ hai: Gipformer khi `ASR_SECOND=gipformer` (mặc định), ghim phiên bản, chỉ tải các file
  int8 (khoảng 75 MB). Giấy phép CC BY-NC 4.0: chỉ dùng phi thương mại.
- Diarization: `DIARIZATION_MODEL` (mặc định `pyannote/speaker-diarization-community-1`) là model
  gated. Cần `HF_TOKEN` (hoặc token đã lưu bằng `hf auth login`) của tài khoản đã bấm đồng ý
  điều kiện trên trang model.
- Thiếu token, token sai hoặc chưa đồng ý điều kiện thì báo rõ cần làm gì, exit code 2. Thông
  điệp không bao giờ chứa token hay message gốc của Hugging Face (có thể chứa URL kèm token).

Cần extra `asr` và `diarize` (huggingface_hub và faster-whisper được import trong hàm).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TextIO

EXIT_OK = 0
EXIT_FAILED = 2


class ModelCheckError(Exception):
    """Lỗi kèm hướng dẫn cho người chạy. Message không chứa token."""


class Hub(Protocol):
    def get_token(self) -> str | None: ...

    def check_token(self, token: str) -> None: ...

    def check_access(self, repo: str, token: str | None) -> None: ...

    def download(self, spec: ModelSpec, token: str | None, local_only: bool) -> None: ...


def fetch_files(
    repo: str,
    revision: str | None = None,
    files: Sequence[str] = (),
    token: str | None = None,
    local_only: bool = False,
) -> Path:
    """Thư mục của repo trong cache Hugging Face, tải phần còn thiếu. `files` rỗng: cả repo."""
    from huggingface_hub import snapshot_download

    return Path(
        snapshot_download(
            repo,
            revision=revision,
            allow_patterns=list(files) or None,
            token=token,
            local_files_only=local_only,
        )
    )


def _page(repo: str) -> str:
    return f"https://huggingface.co/{repo}"


class HuggingFaceHub:
    """`Hub` thật, dịch lỗi của huggingface_hub thành `ModelCheckError`."""

    def _call(self, repo: str, fn: Callable[[], object]) -> None:
        from huggingface_hub.errors import (
            GatedRepoError,
            HfHubHTTPError,
            LocalEntryNotFoundError,
            RepositoryNotFoundError,
        )

        try:
            fn()
        except GatedRepoError:
            raise ModelCheckError(
                f"tài khoản chưa đồng ý điều kiện của {repo}: mở {_page(repo)} và bấm đồng ý"
            ) from None
        except RepositoryNotFoundError:
            raise ModelCheckError(f"không thấy {repo}, hoặc token không có quyền đọc") from None
        except LocalEntryNotFoundError:
            raise ModelCheckError(
                f"chưa có {repo} trong cache, chạy lại không có --check"
            ) from None
        except HfHubHTTPError as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status == 401:
                raise ModelCheckError("HF_TOKEN không hợp lệ hoặc đã bị thu hồi") from None
            raise ModelCheckError(f"Hugging Face trả lỗi {status} khi đọc {repo}") from None
        except OSError as e:
            raise ModelCheckError(
                f"không kết nối được Hugging Face khi đọc {repo} ({type(e).__name__})"
            ) from None

    def get_token(self) -> str | None:
        from huggingface_hub import get_token

        return os.environ.get("HF_TOKEN") or get_token()

    def check_token(self, token: str) -> None:
        from huggingface_hub import whoami

        self._call("tài khoản", lambda: whoami(token=token))

    def check_access(self, repo: str, token: str | None) -> None:
        from huggingface_hub import auth_check

        self._call(repo, lambda: auth_check(repo, token=token))

    def download(self, spec: ModelSpec, token: str | None, local_only: bool) -> None:
        def fetch() -> None:
            folder = fetch_files(spec.repo, spec.revision, spec.files, token, local_only)
            # Tải dở thì thư mục vẫn có: kiểm từng file cần dùng.
            if any(not (folder / name).is_file() for name in spec.files):
                raise ModelCheckError(f"{spec.repo} thiếu file, chạy lại không có --check")

        self._call(spec.repo, fetch)


@dataclass(frozen=True)
class ModelSpec:
    name: str
    repo: str
    gated: bool
    revision: str | None = None
    files: tuple[str, ...] = ()  # rỗng: cả repo


def model_specs() -> list[ModelSpec]:
    from meeting_pipeline.engines import gipformer, second_asr
    from meeting_pipeline.engines.pyannote import PyannoteConfig
    from meeting_pipeline.engines.whisper import WhisperConfig, asr_repo

    asr = WhisperConfig.from_env().model
    diarize = PyannoteConfig.from_env().model
    specs = [ModelSpec(f"ASR {asr}", asr_repo(asr), gated=False)]
    if second_asr() == "gipformer":
        specs.append(
            ModelSpec(
                "ASR gipformer (CC BY-NC 4.0, phi thương mại)",
                gipformer.MODEL_REPO,
                gated=False,
                revision=gipformer.MODEL_REVISION,
                files=gipformer.MODEL_FILES,
            )
        )
    return [*specs, ModelSpec("diarization", diarize, gated=True)]


def prepare(
    specs: list[ModelSpec],
    hub: Hub,
    check_only: bool = False,
    out: TextIO = sys.stdout,
) -> int:
    """Kiểm quyền rồi tải (hoặc chỉ kiểm cache) từng model. Trả về exit code."""
    token = hub.get_token()
    failed = 0
    if any(s.gated for s in specs) and not token:
        print(
            "lỗi: model diarization là model gated, cần HF_TOKEN (hoặc `hf auth login`) của "
            "tài khoản đã đồng ý điều kiện tại " + _page(next(s.repo for s in specs if s.gated)),
            file=out,
        )
        return EXIT_FAILED
    if token and not check_only:
        try:
            hub.check_token(token)
        except ModelCheckError as e:
            print(f"lỗi: {e}", file=out)
            return EXIT_FAILED
    for spec in specs:
        try:
            if spec.gated and not check_only:
                hub.check_access(spec.repo, token)
            hub.download(spec, token if spec.gated else None, local_only=check_only)
        except ModelCheckError as e:
            print(f"lỗi: {spec.name}: {e}", file=out)
            failed += 1
            continue
        print(
            f"ok: {spec.name} ({spec.repo}) {'có trong cache' if check_only else 'đã tải'}",
            file=out,
        )
    return EXIT_FAILED if failed else EXIT_OK


def select_specs(specs: list[ModelSpec], only: str | None) -> list[ModelSpec]:
    """`only="asr"`: chỉ model công khai, không cần token; `"diarize"`: chỉ model gated."""
    return [s for s in specs if only is None or s.gated == (only == "diarize")]


def main(check_only: bool = False, only: str | None = None) -> int:
    return prepare(select_specs(model_specs(), only), HuggingFaceHub(), check_only=check_only)
