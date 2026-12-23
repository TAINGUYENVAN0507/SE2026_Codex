"""Router nhóm người dùng (BE-20)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.api.deps import get_current_user
from app.api.v1.pending import not_ready
from app.schemas.common import ErrorResponse
from app.schemas.group import (
    GroupDetailOut,
    GroupListOut,
    GroupMemberAdd,
    GroupMemberOut,
    GroupOut,
    GroupWrite,
)

UNAUTHENTICATED = {"model": ErrorResponse, "description": "Chưa đăng nhập"}
NOT_A_MEMBER = {
    "model": ErrorResponse,
    "description": "GROUP_NOT_FOUND: không có nhóm này hoặc không phải thành viên",
}
OWNER_ONLY = {"model": ErrorResponse, "description": "FORBIDDEN: chỉ chủ nhóm làm được"}

router = APIRouter(
    prefix="/groups",
    tags=["Groups"],
    dependencies=[Depends(get_current_user)],
    responses={401: UNAUTHENTICATED},
)

GroupId = Annotated[str, Path(description="UUID của nhóm")]


@router.get("", response_model=GroupListOut, summary="Lấy các nhóm của tôi")
def list_groups() -> GroupListOut:
    """Chỉ trả nhóm mà người đang đăng nhập là thành viên."""
    raise not_ready()


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED, summary="Tạo nhóm")
def create_group(payload: GroupWrite) -> GroupOut:
    """Người tạo là chủ nhóm và là thành viên đầu tiên."""
    raise not_ready()


@router.get(
    "/{group_id}",
    response_model=GroupDetailOut,
    responses={404: NOT_A_MEMBER},
    summary="Lấy thông tin nhóm và thành viên",
)
def get_group(group_id: GroupId) -> GroupDetailOut:
    """Thành viên thấy tên và email của nhau."""
    raise not_ready()


@router.patch(
    "/{group_id}",
    response_model=GroupOut,
    responses={403: OWNER_ONLY, 404: NOT_A_MEMBER},
    summary="Đổi tên nhóm",
)
def rename_group(group_id: GroupId, payload: GroupWrite) -> GroupOut:
    """Chỉ chủ nhóm đổi được tên."""
    raise not_ready()


@router.delete(
    "/{group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={403: OWNER_ONLY, 404: NOT_A_MEMBER},
    summary="Xóa nhóm",
)
def delete_group(group_id: GroupId) -> Response:
    """Xóa luôn các lượt chia sẻ cho nhóm và tin nhắn của nhóm."""
    raise not_ready()


@router.post(
    "/{group_id}/members",
    response_model=GroupMemberOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: OWNER_ONLY,
        404: {
            "model": ErrorResponse,
            "description": "GROUP_NOT_FOUND, hoặc USER_NOT_FOUND khi email chưa có tài khoản",
        },
        409: {"model": ErrorResponse, "description": "ALREADY_GROUP_MEMBER hoặc GROUP_FULL"},
    },
    summary="Thêm thành viên bằng email",
)
def add_group_member(group_id: GroupId, payload: GroupMemberAdd) -> GroupMemberOut:
    """Người mới xem được các cuộc họp và tin nhắn đã có trong nhóm."""
    raise not_ready()


@router.delete(
    "/{group_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        403: OWNER_ONLY,
        404: {
            "model": ErrorResponse,
            "description": "GROUP_NOT_FOUND, hoặc USER_NOT_FOUND khi người đó không ở trong nhóm",
        },
    },
    summary="Xóa thành viên hoặc rời nhóm",
)
def remove_group_member(
    group_id: GroupId,
    user_id: Annotated[str, Path(description="UUID của thành viên; là chính mình để rời nhóm")],
) -> Response:
    """Xóa luôn các lượt chia sẻ của người đó cho nhóm.

    Chủ nhóm rời đi thì người vào nhóm sớm nhất thành chủ nhóm. Không còn ai thì xóa nhóm.
    """
    raise not_ready()
