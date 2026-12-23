"""Router hội thoại và tin nhắn (BE-21)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.api.deps import get_current_user
from app.api.v1.pending import not_ready
from app.schemas.common import ErrorResponse
from app.schemas.conversation import (
    ConversationCreate,
    ConversationListOut,
    ConversationOut,
    MessageCreate,
    MessageListOut,
    MessageOut,
    ReadUpdate,
)

OUTSIDER = {
    "model": ErrorResponse,
    "description": "CONVERSATION_NOT_FOUND: không có hội thoại này hoặc không tham gia",
}

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
    dependencies=[Depends(get_current_user)],
    responses={401: {"model": ErrorResponse, "description": "Chưa đăng nhập"}},
)

ConversationId = Annotated[str, Path(description="UUID của hội thoại")]


@router.get("", response_model=ConversationListOut, summary="Lấy các hội thoại của tôi")
def list_conversations() -> ConversationListOut:
    """Gồm hội thoại hai người và hội thoại của các nhóm đang tham gia."""
    raise not_ready()


@router.post(
    "",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": ConversationOut, "description": "Hội thoại đã có từ trước"},
        404: {"model": ErrorResponse, "description": "USER_NOT_FOUND"},
        422: {
            "model": ErrorResponse,
            "description": "VALIDATION_ERROR, hoặc CANNOT_TARGET_SELF khi email là của chính mình",
        },
    },
    summary="Mở hội thoại hai người",
)
def open_conversation(payload: ConversationCreate) -> ConversationOut:
    """Hội thoại của nhóm có sẵn cùng nhóm nên không cần mở."""
    raise not_ready()


@router.get(
    "/{conversation_id}/messages",
    response_model=MessageListOut,
    responses={404: OUTSIDER},
    summary="Đọc tin nhắn",
)
def list_messages(
    conversation_id: ConversationId,
    after: Annotated[int | None, Query(ge=0, description="Lấy các tin có seq lớn hơn")] = None,
    before: Annotated[int | None, Query(ge=1, description="Lấy các tin có seq nhỏ hơn")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Số tin tối đa")] = 50,
) -> MessageListOut:
    """Không gửi after và before thì trả các tin mới nhất. Gửi cả hai thì trả 422."""
    raise not_ready()


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": MessageOut, "description": "Tin đã gửi trước đó cùng client_message_id"},
        403: {
            "model": ErrorResponse,
            "description": "FORBIDDEN: chỉ chủ cuộc họp gửi được thẻ cuộc họp",
        },
        404: {
            "model": ErrorResponse,
            "description": "CONVERSATION_NOT_FOUND hoặc MEETING_NOT_FOUND",
        },
        429: {
            "model": ErrorResponse,
            "description": "RATE_LIMITED: gửi quá nhanh, chờ theo Retry-After",
            "headers": {
                "Retry-After": {
                    "description": "Số giây phải chờ",
                    "schema": {"type": "string"},
                }
            },
        },
    },
    summary="Gửi tin chữ hoặc thẻ cuộc họp",
)
def send_message(conversation_id: ConversationId, payload: MessageCreate) -> MessageOut:
    """Gửi thẻ cuộc họp là chia sẻ cuộc họp cho người kia hoặc cho nhóm."""
    raise not_ready()


@router.put(
    "/{conversation_id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: OUTSIDER},
    summary="Đánh dấu đã đọc",
)
def mark_read(conversation_id: ConversationId, payload: ReadUpdate) -> Response:
    """Mốc đã đọc chỉ tăng, không lùi."""
    raise not_ready()
