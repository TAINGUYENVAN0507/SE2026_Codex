"""Pydantic schemas cho hội thoại và tin nhắn."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.auth import Email, UserOut
from app.schemas.common import NoNul
from app.schemas.meeting import MeetingStatus

MESSAGE_MAX_LEN = 2000

ConversationKind = Literal["direct", "group"]
MessageKind = Literal["text", "meeting"]


class ConversationCreate(BaseModel):
    """Mở hội thoại hai người."""

    email: Email = Field(..., description="Email đã đăng ký của người kia")

    model_config = ConfigDict(extra="forbid")


class MessageCreate(BaseModel):
    """Gửi tin chữ hoặc thẻ cuộc họp. Gửi đúng một trong hai trường body, meeting_id."""

    client_message_id: UUID = Field(
        ..., description="UUID do client sinh; gửi lại cùng giá trị thì không tạo tin thứ hai"
    )
    body: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_LEN),
            NoNul,
        ]
        | None
    ) = Field(default=None, description="Nội dung tin chữ (1-2000 ký tự)")
    meeting_id: Annotated[str, StringConstraints(min_length=1, max_length=36)] | None = Field(
        default=None,
        description="UUID của cuộc họp cần gửi; chỉ chủ cuộc họp gửi được và gửi là chia sẻ",
    )

    @model_validator(mode="after")
    def exactly_one_content(self) -> Self:
        if (self.body is None) == (self.meeting_id is None):
            raise ValueError("Cần đúng một trong hai trường body hoặc meeting_id.")
        return self

    model_config = ConfigDict(extra="forbid")


class ReadUpdate(BaseModel):
    """Đánh dấu đã đọc tới một tin."""

    seq: int = Field(..., ge=0, description="seq của tin cuối đã thấy; giá trị cũ hơn bị bỏ qua")

    model_config = ConfigDict(extra="forbid")


class MessageSenderOut(BaseModel):
    """Người gửi tin."""

    id: str = Field(..., description="UUID của người gửi")
    display_name: str = Field(..., description="Tên hiển thị của người gửi")

    model_config = ConfigDict(extra="forbid")


class MeetingCardOut(BaseModel):
    """Thẻ cuộc họp. Người đọc không còn quyền xem thì mọi trường khác là null."""

    available: bool = Field(..., description="Người đang đọc còn xem được cuộc họp không")
    id: str | None = Field(..., description="UUID của cuộc họp")
    title: str | None = Field(..., description="Tiêu đề hiện tại của cuộc họp")
    meeting_date: str | None = Field(..., description="Ngày họp định dạng YYYY-MM-DD")
    status: MeetingStatus | None = Field(..., description="Trạng thái xử lý của cuộc họp")

    model_config = ConfigDict(extra="forbid")


class MessageOut(BaseModel):
    """Một tin nhắn."""

    id: str = Field(..., description="UUID của tin")
    seq: int = Field(..., description="Số thứ tự tăng dần trong hội thoại, có thể ngắt quãng")
    kind: MessageKind = Field(..., description="text: tin chữ; meeting: thẻ cuộc họp")
    sender: MessageSenderOut = Field(..., description="Người gửi")
    body: str | None = Field(..., description="Nội dung chữ thuần; null khi kind=meeting")
    meeting: MeetingCardOut | None = Field(..., description="Thẻ cuộc họp; null khi kind=text")
    created_at: datetime | str = Field(..., description="Thời điểm gửi ISO 8601 UTC")

    model_config = ConfigDict(extra="forbid")


class MessageListOut(BaseModel):
    """Một trang tin nhắn."""

    items: list[MessageOut] = Field(
        ..., description="Tin theo seq tăng dần; ít hơn limit nghĩa là đã hết theo chiều đang đọc"
    )

    model_config = ConfigDict(extra="forbid")


class ConversationOut(BaseModel):
    """Một hội thoại của người đang đăng nhập."""

    id: str = Field(..., description="UUID của hội thoại")
    kind: ConversationKind = Field(..., description="direct: hai người; group: cả nhóm")
    title: str = Field(..., description="Tên người kia hoặc tên nhóm")
    group_id: str | None = Field(..., description="UUID của nhóm; null khi kind=direct")
    other_user: UserOut | None = Field(..., description="Người kia; null khi kind=group")
    last_message: MessageOut | None = Field(..., description="Tin cuối; null khi chưa có tin")
    last_message_at: datetime | str | None = Field(
        ..., description="Thời điểm của tin cuối ISO 8601 UTC"
    )
    unread_count: int = Field(..., description="Số tin chưa đọc")

    model_config = ConfigDict(extra="forbid")


class ConversationListOut(BaseModel):
    """Các hội thoại của người đang đăng nhập."""

    items: list[ConversationOut] = Field(
        ..., description="Tối đa 100 hội thoại, có tin mới nhất đứng trước"
    )

    model_config = ConfigDict(extra="forbid")
