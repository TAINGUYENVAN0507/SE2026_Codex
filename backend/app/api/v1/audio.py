"""Router phục vụ stream dữ liệu âm thanh cuộc họp kèm hỗ trợ HTTP Range (RFC 7233)."""

import os
from collections.abc import Generator
from typing import Annotated, BinaryIO

from fastapi import (
    APIRouter,
    Depends,
    Header,
    Response,
    status,
)
from fastapi import (
    Path as FastApiPath,
)
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.api.deps import CurrentUser
from app.core.errors import APIError
from app.db.models.meeting import Meeting
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.services.audio_metadata import audio_extension, audio_media_type
from app.services.retention import is_audio_retention_expired
from app.services.storage import Storage, get_storage


def stream_file_range(
    audio_file: BinaryIO, start: int, length: int, chunk_size: int = 64 * 1024
) -> Generator[bytes, None, None]:
    """Đọc và yield các chunk nhị phân từ file theo khoảng byte xác định."""
    bytes_remaining = length
    audio_file.seek(start)
    while bytes_remaining > 0:
        data = audio_file.read(min(chunk_size, bytes_remaining))
        if not data:
            break
        bytes_remaining -= len(data)
        yield data


class AudioFileResponse(StreamingResponse):
    """Giữ tệp đã mở tới khi phản hồi hoàn tất hoặc client ngắt kết nối."""

    def __init__(
        self,
        audio_file: BinaryIO,
        start: int,
        length: int,
        status_code: int,
        headers: dict[str, str],
    ) -> None:
        self.audio_file = audio_file
        super().__init__(
            stream_file_range(audio_file, start, length), status_code=status_code, headers=headers
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.audio_file.close()


def _parse_byte_range(header: str, file_size: int) -> tuple[int, int]:
    if file_size == 0 or not header.startswith("bytes="):
        raise ValueError

    # Giữ cách xử lý cũ với nhiều khoảng, chỉ phục vụ khoảng đầu tiên.
    first_range = header[6:].split(",", 1)[0]
    start_text, end_text = (part.strip() for part in first_range.split("-", 1))
    if not start_text:
        suffix = int(end_text)
        if suffix <= 0:
            raise ValueError
        return max(0, file_size - suffix), file_size - 1

    start = int(start_text)
    end = min(int(end_text), file_size - 1) if end_text else file_size - 1
    if start < 0 or start > end:
        raise ValueError
    return start, end


def _audio_response(audio_file: BinaryIO, mime_type: str, range_header: str | None) -> Response:
    file_size = os.fstat(audio_file.fileno()).st_size
    headers = {"Accept-Ranges": "bytes", "Content-Type": mime_type}
    if not range_header:
        headers["Content-Length"] = str(file_size)
        return AudioFileResponse(audio_file, 0, file_size, status.HTTP_200_OK, headers)

    try:
        start, end = _parse_byte_range(range_header, file_size)
    except ValueError:
        raise APIError(
            code="RANGE_NOT_SATISFIABLE",
            message="Khoảng dữ liệu Range không hợp lệ.",
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            headers={"Content-Range": f"bytes */{file_size}"},
        ) from None

    length = end - start + 1
    headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    headers["Content-Length"] = str(length)
    return AudioFileResponse(audio_file, start, length, status.HTTP_206_PARTIAL_CONTENT, headers)


def _expired_audio_error() -> APIError:
    return APIError(
        code="AUDIO_EXPIRED",
        message="Tệp âm thanh đã hết hạn lưu trữ.",
        status_code=status.HTTP_410_GONE,
    )


router = APIRouter()


@router.get(
    "/{meeting_id}/audio",
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Toàn bộ luồng tệp âm thanh"},
        206: {"description": "Một phần tệp âm thanh theo HTTP Range"},
        404: {"model": ErrorResponse, "description": "Không tìm thấy cuộc họp hoặc tệp âm thanh"},
        410: {"model": ErrorResponse, "description": "Tệp âm thanh đã hết hạn lưu trữ"},
        416: {"model": ErrorResponse, "description": "Khoảng dữ liệu Range không hợp lệ"},
    },
    summary="Phát luồng dữ liệu âm thanh cuộc họp hỗ trợ HTTP Range",
)
def get_meeting_audio(
    meeting_id: str = FastApiPath(..., description="UUID của cuộc họp"),
    range_header: Annotated[str | None, Header(alias="Range")] = None,
    current_user: CurrentUser = None,  # type: ignore[assignment]
    db: Annotated[Session, Depends(get_db)] = None,  # type: ignore[assignment]
    storage: Annotated[Storage, Depends(get_storage)] = None,  # type: ignore[assignment]
) -> Response:
    """Stream tệp âm thanh của cuộc họp hỗ trợ HTTP Range (RFC 7233)."""
    if db is None or current_user is None or storage is None:
        raise APIError(
            code="NOT_FOUND",
            message="Không tìm thấy cuộc họp.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    meeting = db.execute(select(Meeting).where(Meeting.id == meeting_id)).scalar_one_or_none()
    if meeting is None or meeting.owner_id != current_user.id:
        raise APIError(
            code="NOT_FOUND",
            message="Không tìm thấy cuộc họp.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if is_audio_retention_expired(meeting.retention_until):
        raise _expired_audio_error()

    if not meeting.audio_path:
        raise APIError(
            code="AUDIO_NOT_FOUND",
            message="Cuộc họp không có tệp âm thanh.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    audio_path = storage.resolve_audio_file(meeting.id, meeting.audio_path)
    try:
        if audio_path is None:
            raise FileNotFoundError
        audio_file = audio_path.open("rb")
    except (FileNotFoundError, IsADirectoryError):
        if is_audio_retention_expired(meeting.retention_until):
            raise _expired_audio_error() from None
        raise APIError(
            code="AUDIO_NOT_FOUND",
            message="Không tìm thấy tệp âm thanh trên hệ thống lưu trữ.",
            status_code=status.HTTP_404_NOT_FOUND,
        ) from None

    try:
        mime_type = audio_media_type(audio_extension(meeting.audio_path))
        return _audio_response(audio_file, mime_type, range_header)
    except BaseException:
        audio_file.close()
        raise
