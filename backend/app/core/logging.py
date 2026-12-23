"""Cấu hình structured JSON logging theo chuẩn của dự án."""

import json
import logging
import sysconfig
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from traceback import walk_tb
from types import TracebackType
from typing import Any

# ContextVar lưu trữ request_id của request hiện tại
current_request_id: ContextVar[str | None] = ContextVar("current_request_id", default=None)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_LIBRARY_DIRS = tuple(sysconfig.get_paths()[name] for name in ("stdlib", "purelib", "platlib"))


def _failing_line(trace: TracebackType | None) -> str | None:
    """Dòng cuối thuộc mã của dự án, không kèm đường dẫn tuyệt đối."""
    place = None
    for frame, line in walk_tb(trace):
        filename = frame.f_code.co_filename
        if filename.startswith(_LIBRARY_DIRS):
            continue
        path = Path(filename)
        name = path.relative_to(_BACKEND_DIR) if path.is_relative_to(_BACKEND_DIR) else path.name
        place = f"{name}:{line}"
    return place


class JSONLogFormatter(logging.Formatter):
    """Formatter chuyển log record thành định dạng JSON chuẩn.

    Chỉ log metadata kỹ thuật theo ROADMAP: event, job_id, meeting_id, request_id,
    worker_id, stage, attempt, error_code, duration_sec, status, method, path...
    Cấm log body, cookie, Authorization token hay transcript người dùng (privacy-security.md).
    """

    ALLOWED_FIELDS = (
        "event",
        "job_id",
        "meeting_id",
        "request_id",
        "worker_id",
        "claim_id",
        "stage",
        "attempt",
        "error_code",
        "exception_type",
        "duration_sec",
        "status",
        "method",
        "path",
        "status_code",
        "duration_ms",
        "summary_version",
        "content_changed",
        "user_edits_preserved",
        "removed_ai_items",
        "from_model",
        "to_model",
        "http_status",
    )

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or current_request_id.get(),
        }

        # Bổ sung các field cấu trúc được phép (ROADMAP & HTTP request)
        for key in self.ALLOWED_FIELDS:
            val = getattr(record, key, None)
            if val is not None:
                log_entry[key] = val

        if record.exc_info and not record.exc_text:
            # Chỉ ghi loại và vị trí, không ghi message hoặc stack trace chứa PII
            exc_type, _, trace = record.exc_info
            log_entry["exception_type"] = exc_type.__name__ if exc_type else "Exception"
            log_entry["exception_at"] = _failing_line(trace)

        return json.dumps(log_entry, ensure_ascii=False)


def setup_logging(log_level: int = logging.INFO) -> None:
    """Cấu hình root logger và app logger sử dụng JSONLogFormatter."""
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.disabled = False

    # Đảm bảo các logger ứng dụng không bị vô hiệu hóa bởi fileConfig bên ngoài
    for logger in logging.root.manager.loggerDict.values():
        if isinstance(logger, logging.Logger):
            logger.disabled = False

    # Không xóa handler phục vụ kiểm thử (như pytest LogCaptureHandler)
    has_json_handler = False
    for handler in list(root_logger.handlers):
        if "LogCapture" in type(handler).__name__:
            continue
        if isinstance(handler, logging.StreamHandler) and isinstance(
            handler.formatter, JSONLogFormatter
        ):
            has_json_handler = True
            continue
        root_logger.removeHandler(handler)

    if not has_json_handler:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(JSONLogFormatter())
        root_logger.addHandler(stream_handler)

    # Uvicorn gắn sẵn handler in cả message của exception, trong đó có thể có dữ liệu người dùng
    # (SQLAlchemy kèm tham số câu lệnh). Đưa các logger này về handler JSON ở trên.
    for name in ("uvicorn", "uvicorn.error"):
        server_logger = logging.getLogger(name)
        server_logger.handlers.clear()
        server_logger.propagate = True
