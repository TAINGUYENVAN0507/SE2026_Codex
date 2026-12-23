"""Router hội thoại và tin nhắn (BE-21)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.db.session import get_db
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
from app.services.conversations_service import (
    list_conversation_messages,
    list_user_conversations,
    mark_conversation_read,
    open_direct_conversation,
    send_conversation_message,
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
def list_conversations(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ConversationListOut:
    """Gồm hội thoại hai người và hội thoại của các nhóm đang tham gia."""
    return list_user_conversations(db, current_user.id)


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
def open_conversation(
    payload: ConversationCreate,
    response: Response,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ConversationOut:
    """Hội thoại của nhóm có sẵn cùng nhóm nên không cần mở."""
    conv_out, created = open_direct_conversation(db, current_user.id, payload.email)
    if not created:
        response.status_code = status.HTTP_200_OK
    return conv_out


@router.get(
    "/{conversation_id}/messages",
    response_model=MessageListOut,
    responses={404: OUTSIDER},
    summary="Đọc tin nhắn",
)
def list_messages(
    conversation_id: ConversationId,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    after: Annotated[int | None, Query(ge=0, description="Lấy các tin có seq lớn hơn")] = None,
    before: Annotated[int | None, Query(ge=1, description="Lấy các tin có seq nhỏ hơn")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Số tin tối đa")] = 50,
) -> MessageListOut:
    """Không gửi after và before thì trả các tin mới nhất. Gửi cả hai thì trả 422."""
    return list_conversation_messages(
        db,
        conversation_id,
        current_user.id,
        after=after,
        before=before,
        limit=limit,
    )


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
def send_message(
    conversation_id: ConversationId,
    payload: MessageCreate,
    response: Response,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> MessageOut:
    """Gửi thẻ cuộc họp là chia sẻ cuộc họp cho người kia hoặc cho nhóm."""
    msg_out, created = send_conversation_message(
        db,
        conversation_id,
        current_user.id,
        client_message_id=str(payload.client_message_id),
        body=payload.body,
        meeting_id=payload.meeting_id,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return msg_out


@router.put(
    "/{conversation_id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: OUTSIDER},
    summary="Đánh dấu đã đọc",
)
def mark_read(
    conversation_id: ConversationId,
    payload: ReadUpdate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Mốc đã đọc chỉ tăng, không lùi."""
    mark_conversation_read(db, conversation_id, current_user.id, payload.seq)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
