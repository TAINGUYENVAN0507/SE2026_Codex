"""Khóa JWT mẫu trong `.env.example` không được dùng cho production (BE-16, PRIV).

README hướng dẫn `cp .env.example .env`. Giá trị mẫu nằm công khai trong repo, nên ai biết nó
cũng ký được token hợp lệ. Ca bảo vệ (C, 2026-12-01, review #90):
- `main` `176d1c0`: khóa mẫu dài 31 ký tự, production từ chối vì ngắn hơn 32 ký tự. Xanh.
- #90 head `dd7bcd8`: khóa mẫu mới dài 68 ký tự, production nhận. Đỏ.
Đổi khóa mẫu thì validator production phải chặn đúng giá trị mới.
"""

import secrets
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import EXAMPLE_JWT_SECRET, Settings

EXAMPLE_ENV = Path(__file__).resolve().parents[3] / ".env.example"


def _example_value(name: str) -> str:
    for line in EXAMPLE_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1]
    raise AssertionError(f"{EXAMPLE_ENV.name} không có {name}")


def test_production_refuses_the_example_jwt_secret() -> None:
    assert _example_value("JWT_SECRET") == EXAMPLE_JWT_SECRET
    with pytest.raises(ValidationError, match="JWT_SECRET không an toàn"):
        Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET=_example_value("JWT_SECRET"))


def test_production_accepts_a_fresh_random_secret() -> None:
    """Đối chứng: production không từ chối mọi khóa, chỉ khóa mẫu và khóa yếu."""
    fresh = secrets.token_urlsafe(48)
    settings = Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET=fresh)
    assert fresh == settings.JWT_SECRET
