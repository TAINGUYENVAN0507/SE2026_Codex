"""Router chia sẻ cuộc họp (BE-20). Chỉ chủ cuộc họp dùng được."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.share import ShareCreate, ShareListOut, ShareOut
from app.services.shares_service import (
    create_meeting_share,
    list_meeting_shares,
    revoke_meeting_share,
)

VIEWER = {"model": ErrorResponse, "description": "FORBIDDEN: người được chia sẻ không làm được"}

router = APIRouter(
    responses={401: {"model": ErrorResponse, "description": "Chưa đăng nhập"}, 403: VIEWER},
)

MeetingId = Annotated[str, Path(description="UUID của cuộc họp")]


@router.get(
    "/{meeting_id}/shares",
    response_model=ShareListOut,
    responses={404: {"model": ErrorResponse, "description": "MEETING_NOT_FOUND"}},
    summary="Lấy danh sách nơi đang được chia sẻ",
)
def list_shares(
    meeting_id: MeetingId,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ShareListOut:
    """Mỗi nhóm hoặc người nhận là một dòng."""
    return list_meeting_shares(db, meeting_id, current_user.id)


@router.post(
    "/{meeting_id}/shares",
    response_model=ShareOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": ShareOut, "description": "Đã chia sẻ từ trước, trả lượt chia sẻ cũ"},
        404: {
            "model": ErrorResponse,
            "description": "MEETING_NOT_FOUND, GROUP_NOT_FOUND hoặc USER_NOT_FOUND",
        },
        422: {
            "model": ErrorResponse,
            "description": "VALIDATION_ERROR, hoặc CANNOT_TARGET_SELF khi email là của chính mình",
        },
    },
    summary="Chia sẻ cuộc họp cho nhóm hoặc một người",
)
def create_share(
    meeting_id: MeetingId,
    payload: ShareCreate,
    response: Response,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ShareOut:
    """Người nhận chỉ xem, nghe và xuất bản hiện tại."""
    share_out, created = create_meeting_share(
        db,
        meeting_id,
        current_user.id,
        group_id=payload.group_id,
        email=payload.email,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return share_out


@router.delete(
    "/{meeting_id}/shares/{share_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"model": ErrorResponse, "description": "MEETING_NOT_FOUND hoặc SHARE_NOT_FOUND"}
    },
    summary="Thu hồi một lượt chia sẻ",
)
def revoke_share(
    meeting_id: MeetingId,
    share_id: Annotated[str, Path(description="UUID của lượt chia sẻ")],
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Người nhận mất quyền ngay, trừ khi còn được chia sẻ qua nơi khác."""
    revoke_meeting_share(db, meeting_id, share_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
