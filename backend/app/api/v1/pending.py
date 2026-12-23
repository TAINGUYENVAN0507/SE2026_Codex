"""Chỗ giữ cho API đã chốt hợp đồng nhưng chưa có phần xử lý. Xóa file khi không còn ai dùng."""

from fastapi import HTTPException, status


def not_ready() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Tính năng này đang được phát triển.",
    )
