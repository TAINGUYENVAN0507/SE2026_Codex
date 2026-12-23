"""Pydantic schemas cho nhóm người dùng."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.auth import Email
from app.schemas.common import NoNul

GROUP_NAME_MAX_LEN = 100
GROUP_MAX_MEMBERS = 50


class GroupWrite(BaseModel):
    """Tạo nhóm hoặc đổi tên nhóm."""

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=GROUP_NAME_MAX_LEN),
        NoNul,
    ] = Field(..., description="Tên nhóm (1-100 ký tự)")

    model_config = ConfigDict(extra="forbid")


class GroupMemberAdd(BaseModel):
    """Thêm một người vào nhóm bằng đúng email đã đăng ký."""

    email: Email = Field(..., description="Email của người cần thêm")

    model_config = ConfigDict(extra="forbid")


class GroupOut(BaseModel):
    """Thông tin nhóm."""

    id: str = Field(..., description="UUID của nhóm")
    name: str = Field(..., description="Tên nhóm")
    member_count: int = Field(..., description="Số thành viên, tính cả chủ nhóm")
    is_owner: bool = Field(..., description="Người đang đăng nhập có phải chủ nhóm không")
    created_at: datetime | str = Field(..., description="Thời điểm tạo nhóm ISO 8601 UTC")

    model_config = ConfigDict(extra="forbid")


class GroupMemberOut(BaseModel):
    """Một thành viên của nhóm."""

    user_id: str = Field(..., description="UUID của thành viên")
    display_name: str = Field(..., description="Tên hiển thị")
    email: str = Field(..., description="Email, chỉ thành viên cùng nhóm thấy")
    is_owner: bool = Field(..., description="Thành viên này có phải chủ nhóm không")
    joined_at: datetime | str = Field(..., description="Thời điểm vào nhóm ISO 8601 UTC")

    model_config = ConfigDict(extra="forbid")


class GroupDetailOut(GroupOut):
    """Thông tin nhóm kèm danh sách thành viên."""

    members: list[GroupMemberOut] = Field(..., description="Thành viên theo thứ tự vào nhóm")

    model_config = ConfigDict(extra="forbid")


class GroupListOut(BaseModel):
    """Các nhóm mà người đang đăng nhập là thành viên."""

    items: list[GroupOut] = Field(..., description="Danh sách nhóm, mới tạo đứng trước")

    model_config = ConfigDict(extra="forbid")
