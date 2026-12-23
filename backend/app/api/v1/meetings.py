import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi import Path as FastApiPath
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.api.v1.action_items import router as action_items_router
from app.api.v1.action_items import serialize_action_item
from app.api.v1.audio import router as audio_router
from app.api.v1.edits import router as edits_router
from app.api.v1.export import router as export_router
from app.api.v1.jobs import meeting_jobs_router
from app.api.v1.segments import router as segments_router
from app.api.v1.shares import router as shares_router
from app.api.v1.speakers import router as speakers_router
from app.api.v1.summary import router as summary_router
from app.api.v1.transcript import router as transcript_router
from app.core.errors import APIError
from app.core.validators import (
    validate_idempotency_key,
    validate_iso_date,
    validate_meeting_title,
)
from app.db.models.meeting import Meeting
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.meeting import (
    MeetingCreateOut,
    MeetingDetailOut,
    MeetingListOut,
    MeetingPatch,
    MeetingScope,
    MeetingSource,
    MeetingStatus,
)
from app.services.audio_validator import probe_audio
from app.services.audit import record_edit
from app.services.erasure import erase_meeting
from app.services.meetings.access import (
    owned_by,
    require_meeting,
    require_meeting_with_columns,
    shared_only_with,
)
from app.services.meetings.artifact_reads import (
    meeting_artifact_states,
    meeting_diarization_status,
    meeting_summary_status,
)
from app.services.meetings.queries import (
    escape_like_wildcards,
    load_latest_jobs_by_meeting,
    serialize_meeting_detail,
    serialize_meeting_summary,
    speaker_count_column,
)
from app.services.meetings.upload import handle_meeting_upload
from app.services.storage import Storage, get_storage

router = APIRouter(
    prefix="/meetings",
    tags=["Meetings"],
    dependencies=[Depends(get_current_user)],
)

logger = logging.getLogger("backend.api.meetings")

__all__ = ["probe_audio", "router", "serialize_action_item", "serialize_meeting_summary"]


@router.get(
    "",
    response_model=MeetingListOut,
    status_code=status.HTTP_200_OK,
    summary="Lấy danh sách cuộc họp có phân trang và lọc",
)
def list_meetings(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
    page: Annotated[int, Query(ge=1, description="Số thứ tự trang (bắt đầu từ 1)")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Số lượng mục trên mỗi trang")] = 10,
    status_filter: Annotated[
        MeetingStatus | None, Query(alias="status", description="Lọc theo trạng thái")
    ] = None,
    q: Annotated[
        str | None,
        Query(max_length=200, description="Tìm kiếm theo tiêu đề cuộc họp"),
    ] = None,
    scope: Annotated[
        MeetingScope,
        Query(description="owned: cuộc họp của tôi; shared: cuộc họp người khác chia sẻ cho tôi"),
    ] = "owned",
) -> MeetingListOut:
    """Lấy danh sách cuộc họp có phân trang và lọc theo trạng thái."""
    is_shared = scope == "shared"
    filter_expr = shared_only_with(current_user.id) if is_shared else owned_by(current_user.id)
    base_query = select(Meeting).where(filter_expr)
    if status_filter is not None:
        base_query = base_query.where(Meeting.status == status_filter)
    if q and q.strip():
        safe_q = escape_like_wildcards(q.strip())
        base_query = base_query.where(Meeting.title.ilike(f"%{safe_q}%", escape="\\"))

    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    offset = (page - 1) * page_size

    if is_shared:
        shared_rows = db.execute(
            base_query.join(Meeting.owner)
            .add_columns(
                User.display_name,
                speaker_count_column(),
                meeting_summary_status(),
                meeting_diarization_status(),
            )
            .order_by(Meeting.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        latest_jobs_by_meeting = load_latest_jobs_by_meeting(db, [row[0].id for row in shared_rows])
        items = [
            serialize_meeting_summary(
                m,
                db,
                latest_job=latest_jobs_by_meeting.get(m.id),
                storage=storage,
                speaker_count=int(speaker_count or 0),
                artifacts=meeting_artifact_states(m.status, summary_status, diarization_status),
                access="viewer",
                owner_name=owner_name,
            )
            for m, owner_name, speaker_count, summary_status, diarization_status in shared_rows
        ]
    else:
        rows = db.execute(
            base_query.add_columns(
                speaker_count_column(), meeting_summary_status(), meeting_diarization_status()
            )
            .order_by(Meeting.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        latest_jobs_by_meeting = load_latest_jobs_by_meeting(db, [row[0].id for row in rows])
        items = [
            serialize_meeting_summary(
                m,
                db,
                latest_job=latest_jobs_by_meeting.get(m.id),
                storage=storage,
                speaker_count=int(speaker_count or 0),
                artifacts=meeting_artifact_states(m.status, summary_status, diarization_status),
            )
            for m, speaker_count, summary_status, diarization_status in rows
        ]
    return MeetingListOut(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "",
    response_model=MeetingCreateOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse, "description": "Thiếu header Idempotency-Key"},
        422: {
            "model": ErrorResponse,
            "description": "Dữ liệu không hợp lệ hoặc Idempotency-Key đã dùng cho nội dung khác",
        },
    },
    summary="Tải lên tệp âm thanh và tạo cuộc họp mới",
)
def create_meeting(
    file: Annotated[UploadFile, File(description="Tệp âm thanh cuộc họp")],
    response: Response,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
    title: Annotated[
        str | None, Form(description="Tiêu đề cuộc họp tùy chọn (1-200 ký tự)")
    ] = None,
    source: Annotated[
        MeetingSource, Form(description="Nguồn âm thanh: upload hoặc recording")
    ] = "upload",
    num_speakers: Annotated[
        int | None, Form(ge=1, le=10, description="Gợi ý số lượng người nói (1-10)")
    ] = None,
    meeting_date: Annotated[
        str | None,
        Form(
            pattern=r"^\d{4}-\d{2}-\d{2}$",
            description="Ngày diễn ra cuộc họp YYYY-MM-DD",
        ),
    ] = None,
    consent_confirmed: Annotated[
        bool, Form(description="Xác nhận người tham gia đã đồng ý ghi âm")
    ] = False,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)] = None,
) -> MeetingCreateOut:
    """Tải lên file âm thanh và khởi tạo cuộc họp kèm job xử lý."""
    cleaned_key = validate_idempotency_key(idempotency_key, required=True)
    assert cleaned_key is not None

    if not consent_confirmed:
        raise APIError(
            code="CONSENT_REQUIRED",
            message="Cần xác nhận đồng ý xử lý dữ liệu trước khi tải lên.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    cleaned_title = validate_meeting_title(title) if title is not None else None
    cleaned_meeting_date = validate_iso_date(meeting_date, "Ngày diễn ra cuộc họp")

    result, is_replayed, replay_code = handle_meeting_upload(
        db=db,
        storage=storage,
        file=file,
        user_id=current_user.id,
        idempotency_key=cleaned_key,
        title=cleaned_title,
        source=source,
        num_speakers=num_speakers,
        meeting_date=cleaned_meeting_date,
        probe=probe_audio,
    )

    if is_replayed:
        response.headers["Idempotent-Replayed"] = "true"
        if replay_code:
            response.status_code = replay_code

    return result


@router.get(
    "/{meeting_id}",
    response_model=MeetingDetailOut,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"model": ErrorResponse, "description": "Không tìm thấy cuộc họp"},
    },
    summary="Lấy chi tiết cuộc họp",
)
def get_meeting(
    meeting_id: Annotated[str, FastApiPath(description="UUID của cuộc họp cần lấy thông tin")],
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
) -> MeetingDetailOut:
    """Trả về chi tiết cuộc họp từ cơ sở dữ liệu."""
    meeting, access, (summary_status, diarization_status) = require_meeting_with_columns(
        db,
        meeting_id,
        current_user.id,
        meeting_summary_status(),
        meeting_diarization_status(),
        need="read",
    )
    owner = db.get(User, meeting.owner_id) if access == "viewer" else None
    owner_name = owner.display_name if owner is not None else None
    artifacts = meeting_artifact_states(meeting.status, summary_status, diarization_status)
    return serialize_meeting_detail(
        meeting,
        db,
        storage=storage,
        artifacts=artifacts,
        access=access,
        owner_name=owner_name,
    )


@router.patch(
    "/{meeting_id}",
    response_model=MeetingDetailOut,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"model": ErrorResponse, "description": "Không tìm thấy cuộc họp"},
        409: {
            "model": ErrorResponse,
            "description": "Xung đột phiên bản version của cuộc họp",
        },
        422: {"model": ErrorResponse, "description": "Dữ liệu không hợp lệ"},
    },
    summary="Chỉnh sửa thông tin cuộc họp (tiêu đề)",
)
def patch_meeting(
    meeting_id: Annotated[str, FastApiPath(description="UUID của cuộc họp")],
    payload: MeetingPatch,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
    request: Request,
) -> MeetingDetailOut:
    """Chỉnh sửa tiêu đề cuộc họp có kiểm tra optimistic locking nguyên tử."""
    meeting, _ = require_meeting(db, meeting_id, current_user.id, need="write")

    if payload.version != meeting.version:
        raise APIError(
            code="VERSION_CONFLICT",
            message="Cuộc họp đã được cập nhật ở nơi khác. Vui lòng tải lại.",
            status_code=status.HTTP_409_CONFLICT,
            details={
                "entity": "meeting",
                "current": {"id": meeting.id, "version": meeting.version},
            },
        )

    fields_set = payload.model_fields_set
    new_title = meeting.title
    if "title" in fields_set:
        new_title = validate_meeting_title(payload.title)

    # Kiểm tra no-op (không đổi giá trị)
    if new_title == meeting.title:
        return serialize_meeting_detail(meeting, db, storage=storage)

    old_title = meeting.title
    now = datetime.now(UTC)
    new_version = payload.version + 1

    stmt = (
        update(Meeting)
        .where(
            Meeting.id == meeting.id,
            owned_by(current_user.id),
            Meeting.version == payload.version,
        )
        .values(
            title=new_title,
            version=new_version,
            updated_at=now,
        )
    )
    res = db.execute(stmt)
    if res.rowcount == 0:
        db.rollback()
        curr_meeting = db.execute(
            select(Meeting).where(Meeting.id == meeting.id, owned_by(current_user.id))
        ).scalar_one_or_none()
        curr_ver = curr_meeting.version if curr_meeting else payload.version
        raise APIError(
            code="VERSION_CONFLICT",
            message="Cuộc họp đã được cập nhật ở nơi khác. Vui lòng tải lại.",
            status_code=status.HTTP_409_CONFLICT,
            details={
                "entity": "meeting",
                "current": {"id": meeting.id, "version": curr_ver},
            },
        )

    record_edit(
        db,
        meeting_id=meeting.id,
        entity_type="meeting",
        entity_id=meeting.id,
        action="update",
        actor_id=current_user.id,
        field="title",
        before={"title": old_title},
        after={"title": new_title},
        entity_version_after=new_version,
        request_id=getattr(getattr(request, "state", None), "request_id", None),
        created_at=now,
    )
    db.commit()
    db.refresh(meeting)
    return serialize_meeting_detail(meeting, db, storage=storage)


@router.delete(
    "/{meeting_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        204: {"description": "Cuộc họp đã được xóa thành công"},
        404: {"model": ErrorResponse, "description": "Không tìm thấy cuộc họp"},
    },
    summary="Xóa cuộc họp",
)
def delete_meeting(
    meeting_id: Annotated[str, FastApiPath(description="UUID của cuộc họp cần xóa")],
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[Storage, Depends(get_storage)],
) -> Response:
    """Xóa cuộc họp cùng file audio, artifacts và toàn bộ dữ liệu liên quan."""
    erase_meeting(
        db=db,
        storage=storage,
        meeting_id=meeting_id,
        current_user_id=current_user.id,
    )
    logger.info("Đã xóa cuộc họp: meeting_id=%s", meeting_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


router.include_router(audio_router)
router.include_router(transcript_router)
router.include_router(segments_router)
router.include_router(speakers_router)
router.include_router(summary_router)
router.include_router(action_items_router)
router.include_router(meeting_jobs_router)
router.include_router(edits_router)
router.include_router(export_router)
router.include_router(shares_router)
