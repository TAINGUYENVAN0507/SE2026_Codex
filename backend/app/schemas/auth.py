"""Pydantic schemas cho xác thực người dùng (Auth)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import NoNul

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, max_length=255, pattern=EMAIL_PATTERN),
    NoNul,
]


class UserOut(BaseModel):
    """Thông tin người dùng cơ bản."""

    id: str = Field(..., description="UUID của người dùng")
    email: str = Field(..., description="Email người dùng")
    display_name: str = Field(..., description="Tên hiển thị của người dùng")

    model_config = ConfigDict(extra="forbid")


class UserMeOut(BaseModel):
    """Hợp đồng thông tin người dùng hiện tại (GET /auth/me)."""

    user: UserOut = Field(..., description="Thông tin người dùng")

    model_config = ConfigDict(extra="forbid")


class LoginRequest(BaseModel):
    """Thông tin đăng nhập."""

    email: str = Field(..., description="Email đăng nhập")
    password: str = Field(..., min_length=1, description="Mật khẩu")

    model_config = ConfigDict(extra="forbid")


class RegisterRequest(BaseModel):
    """Thông tin tự đăng ký tài khoản. Email được chuẩn hóa về chữ thường."""

    email: Email = Field(..., description="Email đăng nhập")
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ] = Field(..., description="Tên hiển thị")
    password: str = Field(
        ..., min_length=8, max_length=128, description="Mật khẩu, giữ nguyên khoảng trắng"
    )

    model_config = ConfigDict(extra="forbid")


class LoginResponse(BaseModel):
    """Kết quả đăng nhập thành công."""

    user: UserOut = Field(..., description="Thông tin người dùng đã đăng nhập")

    model_config = ConfigDict(extra="forbid")
