"""Cấu hình kết nối và session database SQLAlchemy 2."""

from collections.abc import Generator
from functools import lru_cache

from prometheus_client import Histogram
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.core.config import get_settings

POOL_ACQUIRE = Histogram(
    "db_pool_acquire_seconds",
    "Chờ lấy kết nối, gồm tạo mới và pre-ping.",
    buckets=(0.0001, 0.001, 0.005, 0.01, 0.025, 0.1, 0.5, 1, 2, 5, 10),
)


class TimedPool(QueuePool):
    def connect(self):
        with POOL_ACQUIRE.time():
            return super().connect()


@lru_cache
def _engine_for(url: str):
    # Một engine (một pool) cho mỗi URL trong suốt vòng đời process. Trước đây mỗi request tạo
    # engine mới và không đóng, nên 40 request đồng thời cạn max_connections của Postgres.
    # pool_pre_ping để tự reconnect khi connection bị ngắt.
    settings = get_settings()
    if url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)
    return create_engine(
        url,
        pool_pre_ping=True,
        poolclass=TimedPool,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT_SEC,
    )


def get_engine():
    """Lấy SQLAlchemy engine dùng chung theo DATABASE_URL trong settings."""
    return _engine_for(get_settings().DATABASE_URL)


def get_session_factory(engine=None):
    """Tạo sessionmaker gắn với engine tương ứng."""
    if engine is None:
        engine = get_engine()
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Dependency cung cấp SQLAlchemy session cho FastAPI request."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
