"""Pydantic schemas cho lượt chia sẻ cuộc họp."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.auth import Email, UserOut

ShareKind = Literal["group", "user"]


class ShareCreate(BaseModel):
    """Chia sẻ cho một nhóm hoặc một người. Gửi đúng một trong hai trường."""

    group_id: Annotated[str, StringConstraints(min_length=1, max_length=36)] | None = Field(
        default=None, description="UUID của nhóm mà chủ cuộc họp đang tham gia"
    )
    email: Email | None = Field(default=None, description="Email đã đăng ký của người nhận")

    @model_validator(mode="after")
    def exactly_one_target(self) -> Self:
        if (self.group_id is None) == (self.email is None):
            raise ValueError("Cần đúng một trong hai trường group_id hoặc email.")
        return self

    model_config = ConfigDict(extra="forbid")


class ShareGroupOut(BaseModel):
    """Nhóm được chia sẻ."""

    id: str = Field(..., description="UUID của nhóm")
    name: str = Field(..., description="Tên nhóm")

    model_config = ConfigDict(extra="forbid")


class ShareOut(BaseModel):
    """Một lượt chia sẻ của cuộc họp."""

    id: str = Field(..., description="UUID của lượt chia sẻ")
    kind: ShareKind = Field(..., description="group: chia sẻ cho nhóm; user: cho một người")
    group: ShareGroupOut | None = Field(..., description="Nhóm nhận; null khi kind=user")
    user: UserOut | None = Field(..., description="Người nhận; null khi kind=group")
    created_at: datetime | str = Field(..., description="Thời điểm chia sẻ ISO 8601 UTC")

    model_config = ConfigDict(extra="forbid")


class ShareListOut(BaseModel):
    """Các lượt chia sẻ đang có của cuộc họp."""

    items: list[ShareOut] = Field(..., description="Danh sách lượt chia sẻ, mới nhất trước")

    model_config = ConfigDict(extra="forbid")
