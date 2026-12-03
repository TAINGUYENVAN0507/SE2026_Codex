"""Service xử lý tính idempotent cho các thao tác HTTP POST."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.db.models.idempotency import IdempotencyKey

IDEMPOTENCY_TTL = timedelta(hours=24)


@dataclass
class IdempotencyCheckResult:
    """Kết quả kiểm tra tính idempotent."""

    is_replayed: bool
    response_code: int | None = None
    response_body: dict[str, Any] | None = None
    record_id: str | None = None


class IdempotencyService:
    """Service quản lý trạng thái idempotent theo (user_id, key, endpoint)."""

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))

    def check_or_start(
        self,
        session: Session,
        user_id: str,
        key: str,
        endpoint: str,
        request_hash: str | None = None,
    ) -> IdempotencyCheckResult:
        """Kiểm tra hoặc bắt đầu một yêu cầu idempotent.

        - Chưa có hoặc hết hạn TTL: tạo record mới với status 'processing'.
        - Đang xử lý: ném APIError 409 REQUEST_IN_PROGRESS.
        - Đã hoàn thành (chưa hết hạn): trả về kết quả cũ với is_replayed=True.
        """
        now = self._clock()
        cutoff_time = now - IDEMPOTENCY_TTL

        # Tìm bản ghi theo (user_id, key, endpoint)
        record = session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == key,
                IdempotencyKey.endpoint == endpoint,
            )
        ).scalar_one_or_none()

        if record is not None:
            # Kiểm tra hết hạn TTL
            created_at = record.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)

            if created_at < cutoff_time:
                # Đã hết hạn TTL: xóa bản ghi cũ
                session.execute(delete(IdempotencyKey).where(IdempotencyKey.id == record.id))
                session.flush()
                record = None
            elif (
                record.status != "failed"
                and record.request_hash
                and request_hash
                and record.request_hash != request_hash
            ):
                raise APIError(
                    code="IDEMPOTENCY_KEY_REUSED",
                    message="Idempotency-Key đã được dùng cho nội dung yêu cầu khác.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            elif record.status == "processing":
                raise APIError(
                    code="REQUEST_IN_PROGRESS",
                    message="Yêu cầu đang được xử lý, vui lòng chờ trong giây lát.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            elif record.status == "completed":
                return IdempotencyCheckResult(
                    is_replayed=True,
                    response_code=record.response_code or 200,
                    response_body=record.response_body or {},
                    record_id=record.id,
                )
            else:
                # Trạng thái failed: xóa để cho phép thử lại
                session.execute(delete(IdempotencyKey).where(IdempotencyKey.id == record.id))
                session.flush()
                record = None

        # Tạo record mới trạng thái 'processing'
        new_record = IdempotencyKey(
            id=str(uuid.uuid4()),
            user_id=user_id,
            key=key,
            endpoint=endpoint,
            status="processing",
            request_hash=request_hash,
            created_at=now,
        )
        try:
            session.add(new_record)
            session.flush()
        except IntegrityError as exc:
            session.rollback()
            # Race condition: một luồng song song khác vừa ghi bản ghi cùng key
            existing = session.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.user_id == user_id,
                    IdempotencyKey.key == key,
                    IdempotencyKey.endpoint == endpoint,
                )
            ).scalar_one_or_none()
            if (
                existing
                and existing.request_hash
                and request_hash
                and existing.request_hash != request_hash
            ):
                raise APIError(
                    code="IDEMPOTENCY_KEY_REUSED",
                    message="Idempotency-Key đã được dùng cho nội dung yêu cầu khác.",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                ) from exc
            if existing and existing.status == "completed":
                return IdempotencyCheckResult(
                    is_replayed=True,
                    response_code=existing.response_code or 200,
                    response_body=existing.response_body or {},
                    record_id=existing.id,
                )
            raise APIError(
                code="REQUEST_IN_PROGRESS",
                message="Yêu cầu đang được xử lý, vui lòng chờ trong giây lát.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc

        return IdempotencyCheckResult(
            is_replayed=False,
            record_id=new_record.id,
        )

    def complete(
        self,
        session: Session,
        record_id: str,
        response_code: int,
        response_body: dict[str, Any],
    ) -> None:
        """Đánh dấu hoàn thành yêu cầu và lưu response body/code (trực tiếp qua UPDATE)."""
        session.execute(
            update(IdempotencyKey)
            .where(IdempotencyKey.id == record_id)
            .values(
                status="completed",
                response_code=response_code,
                response_body=response_body,
            )
        )

    def fail(self, session: Session, record_id: str) -> None:
        """Xóa hoặc đánh dấu thất bại khi xảy ra lỗi để cho phép thử lại sau."""
        session.execute(delete(IdempotencyKey).where(IdempotencyKey.id == record_id))
