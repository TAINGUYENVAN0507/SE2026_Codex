"""Router nhóm người dùng (BE-20)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.group import (
    GroupDetailOut,
    GroupListOut,
    GroupMemberAdd,
    GroupMemberOut,
    GroupOut,
    GroupWrite,
)
from app.services.groups_service import (
    add_member_by_email,
    create_user_group,
    delete_user_group,
    get_group_detail,
    list_user_groups,
    remove_member_from_group,
    rename_user_group,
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
def list_groups(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> GroupListOut:
    """Chỉ trả nhóm mà người đang đăng nhập là thành viên."""
    return list_user_groups(db, current_user.id)


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED, summary="Tạo nhóm")
def create_group(
    payload: GroupWrite,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> GroupOut:
    """Người tạo là chủ nhóm và là thành viên đầu tiên."""
    return create_user_group(db, current_user.id, payload.name)


@router.get(
    "/{group_id}",
    response_model=GroupDetailOut,
    responses={404: NOT_A_MEMBER},
    summary="Lấy thông tin nhóm và thành viên",
)
def get_group(
    group_id: GroupId,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> GroupDetailOut:
    """Thành viên thấy tên và email của nhau."""
    return get_group_detail(db, group_id, current_user.id)


@router.patch(
    "/{group_id}",
    response_model=GroupOut,
    responses={403: OWNER_ONLY, 404: NOT_A_MEMBER},
    summary="Đổi tên nhóm",
)
def rename_group(
    group_id: GroupId,
    payload: GroupWrite,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> GroupOut:
    """Chỉ chủ nhóm đổi được tên."""
    return rename_user_group(db, group_id, current_user.id, payload.name)


@router.delete(
    "/{group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={403: OWNER_ONLY, 404: NOT_A_MEMBER},
    summary="Xóa nhóm",
)
def delete_group(
    group_id: GroupId,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Xóa luôn các lượt chia sẻ cho nhóm và tin nhắn của nhóm."""
    delete_user_group(db, group_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
def add_group_member(
    group_id: GroupId,
    payload: GroupMemberAdd,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> GroupMemberOut:
    """Người mới xem được các cuộc họp và tin nhắn đã có trong nhóm."""
    return add_member_by_email(db, group_id, current_user.id, payload.email)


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
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Xóa luôn các lượt chia sẻ của người đó cho nhóm.

    Chủ nhóm rời đi thì người vào nhóm sớm nhất thành chủ nhóm. Không còn ai thì xóa nhóm.
    """
    remove_member_from_group(db, group_id, user_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
