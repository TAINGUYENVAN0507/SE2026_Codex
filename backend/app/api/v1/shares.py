"""Router chia sẻ cuộc họp (BE-20). Chỉ chủ cuộc họp dùng được."""

from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from app.api.v1.pending import not_ready
from app.schemas.common import ErrorResponse
from app.schemas.share import ShareCreate, ShareListOut, ShareOut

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
def list_shares(meeting_id: MeetingId) -> ShareListOut:
    """Mỗi nhóm hoặc người nhận là một dòng."""
    raise not_ready()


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
def create_share(meeting_id: MeetingId, payload: ShareCreate) -> ShareOut:
    """Người nhận chỉ xem, nghe và xuất bản hiện tại."""
    raise not_ready()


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
) -> Response:
    """Người nhận mất quyền ngay, trừ khi còn được chia sẻ qua nơi khác."""
    raise not_ready()
