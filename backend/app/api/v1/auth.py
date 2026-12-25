from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.config import Settings, get_settings
from app.core.errors import APIError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, UserMeOut, UserOut
from app.schemas.common import ErrorResponse
from app.services.erasure import erase_user
from app.services.storage import Storage, get_storage

router = APIRouter(prefix="/auth", tags=["Auth"])


def _start_session(response: Response, user: User) -> LoginResponse:
    """Đặt cookie phiên cho user và trả thông tin của user đó."""
    settings = get_settings()
    response.set_cookie(
        key="session_token",
        value=create_access_token(user.id),
        # Hết hạn cùng token. Không có hạn thì điện thoại xóa cookie khi app bị tắt hẳn (FE-23).
        max_age=settings.JWT_EXPIRE_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=(settings.ENVIRONMENT == "production"),
    )
    return LoginResponse(user=UserOut(id=user.id, email=user.email, display_name=user.display_name))


def _find_by_email(db: Session, email: str) -> User | None:
    """Đúng chuỗi đã gõ trước (tài khoản cũ có thể có chữ hoa), rồi tới dạng chữ thường."""
    for candidate in dict.fromkeys((email, email.strip().lower())):
        user = db.execute(select(User).where(User.email == candidate)).scalar_one_or_none()
        if user:
            return user
    return None


def _email_taken(db: Session, email: str) -> bool:
    return (
        db.execute(select(User.id).where(func.lower(User.email) == email).limit(1)).first()
        is not None
    )


@router.post(
    "/register",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: {"model": ErrorResponse, "description": "Máy chủ đang tắt tự đăng ký"},
        409: {"model": ErrorResponse, "description": "Email đã được dùng"},
        422: {"model": ErrorResponse, "description": "Dữ liệu đăng ký không hợp lệ"},
    },
    summary="Tự đăng ký tài khoản",
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    """Tạo tài khoản và vào luôn phiên đăng nhập của tài khoản đó."""
    if not settings.ALLOW_REGISTRATION:
        raise APIError(
            code="REGISTRATION_DISABLED",
            message="Máy chủ này không mở tự đăng ký.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    taken = APIError(
        code="EMAIL_ALREADY_REGISTERED",
        message="Email này đã có tài khoản.",
        status_code=status.HTTP_409_CONFLICT,
    )
    if _email_taken(db, payload.email):
        raise taken
    user = User(
        email=payload.email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Yêu cầu khác vừa tạo cùng email sau bước kiểm tra ở trên.
        db.rollback()
        raise taken from None
    return _start_session(response, user)


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Email hoặc mật khẩu không chính xác",
        },
    },
    summary="Đăng nhập người dùng",
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    """Đăng nhập tài khoản cục bộ và trả về session cookie."""
    user = _find_by_email(db, payload.email)
    if not user or not verify_password(payload.password, user.password_hash):
        raise APIError(
            code="INVALID_CREDENTIALS",
            message="Email hoặc mật khẩu không chính xác.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    return _start_session(response, user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Đăng xuất người dùng",
)
def logout() -> Response:
    """Đăng xuất tài khoản và xóa session cookie."""
    settings = get_settings()
    res = Response(status_code=status.HTTP_204_NO_CONTENT)
    res.delete_cookie(
        key="session_token",
        httponly=True,
        samesite="lax",
        secure=(settings.ENVIRONMENT == "production"),
    )
    return res


@router.get(
    "/me",
    response_model=UserMeOut,
    status_code=status.HTTP_200_OK,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Chưa đăng nhập hoặc session đã hết hạn",
        },
    },
    summary="Lấy thông tin người dùng hiện tại",
)
def get_me(current_user: CurrentUser) -> UserMeOut:
    """Trả về thông tin người dùng hiện tại từ session."""
    return UserMeOut(
        user=UserOut(
            id=current_user.id,
            email=current_user.email,
            display_name=current_user.display_name,
        )
    )


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Chưa đăng nhập hoặc session đã hết hạn",
        },
    },
    summary="Xóa tài khoản người dùng và toàn bộ dữ liệu thuộc sở hữu",
)
def delete_me(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
) -> Response:
    """Xóa tài khoản người dùng, toàn bộ cuộc họp, file và session cookie."""
    erase_user(db=db, storage=storage, user_id=current_user.id)
    settings = get_settings()
    res = Response(status_code=status.HTTP_204_NO_CONTENT)
    res.delete_cookie(
        key="session_token",
        httponly=True,
        samesite="lax",
        secure=(settings.ENVIRONMENT == "production"),
    )
    return res
