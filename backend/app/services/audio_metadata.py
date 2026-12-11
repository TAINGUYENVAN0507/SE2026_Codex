"""Định dạng âm thanh dùng chung khi trả metadata và stream."""

AUDIO_MIME_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
    "webm": "audio/webm",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
    "aac": "audio/aac",
}


def audio_extension(path: str | None) -> str:
    """Lấy đuôi tệp đã lưu, dùng WAV cho bản ghi cũ không có đuôi."""
    return path.rsplit(".", 1)[-1].lower() if path and "." in path else "wav"


def audio_media_type(extension: str) -> str:
    """Trả MIME chuẩn theo đuôi tệp đã được chuẩn hóa."""
    return AUDIO_MIME_TYPES.get(extension, "application/octet-stream")
