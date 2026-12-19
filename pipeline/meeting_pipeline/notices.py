"""Chuyển cảnh báo của tiến trình stage về log của worker.

stderr của tiến trình stage không được chép vào log vì có thể kèm nội dung cuộc họp (PRIV-10). Vài
sự kiện người vận hành cần thấy (đổi model LLM, chạy local vì server suy luận lỗi) thì đi qua
stdout dạng `{"event": "notice", "stage", "name", "fields"}`, chỉ gồm tên và trường trong danh sách
cho phép. Cả hai đầu đều lọc bằng `allowed()`.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Iterator, Mapping
from typing import Any

NAMES = frozenset({"llm_fallback", "inference_fallback"})
FIELDS = ("error_code", "from_model", "to_model", "http_status")
MAX_LENGTH = 100

NoticeFn = Callable[[str, dict[str, Any]], None]


def allowed(name: object, fields: Mapping[str, Any]) -> dict[str, Any] | None:
    """Các trường được phép của sự kiện; None nếu sự kiện không nằm trong danh sách."""
    if name not in NAMES:
        return None
    return {
        key: value
        for key in FIELDS
        if isinstance(value := fields.get(key), int | str) and len(str(value)) <= MAX_LENGTH
    }


class _Forwarder(logging.Handler):
    def __init__(self, send: NoticeFn) -> None:
        super().__init__(logging.WARNING)
        self._send = send

    def emit(self, record: logging.LogRecord) -> None:
        name = getattr(record, "event", None)
        fields = allowed(name, vars(record))
        if fields is not None:
            self._send(str(name), fields)


@contextlib.contextmanager
def forwarding(send: NoticeFn) -> Iterator[None]:
    """Trong khối này, log sự kiện của `meeting_pipeline.*` được gửi thêm qua `send`."""
    logger = logging.getLogger("meeting_pipeline")
    handler = _Forwarder(send)
    logger.addHandler(handler)
    try:
        yield
    finally:
        logger.removeHandler(handler)
