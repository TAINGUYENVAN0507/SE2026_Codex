"""Pydantic schemas cho Cuộc họp (Meeting) và Người nói (Speaker)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.job import JobOut, JobStatus

MeetingStatus = Literal["queued", "processing", "ready", "partial", "failed"]
MeetingSource = Literal["upload", "recording"]
MeetingAccess = Literal["owner", "viewer"]
MeetingScope = Literal["owned", "shared"]


class MeetingAudioOut(BaseModel):
    """Thông tin file audio của cuộc họp."""

    available: bool = Field(..., description="Cờ xác định file audio có sẵn để nghe/tải không")
    mime_type: str | None = Field(default=None, description="MIME type của file audio")
    size_bytes: int | None = Field(default=None, description="Dung lượng file tính bằng bytes")
    retention_until: datetime | str | None = Field(
        default=None, description="Thời điểm hết hạn lưu trữ audio theo retention policy"
    )

    model_config = ConfigDict(extra="forbid")


class MeetingArtifactsOut(BaseModel):
    """Trạng thái các artifact AI của cuộc họp."""

    transcript: str = Field(..., description="Trạng thái transcript (pending/ready/failed)")
    diarization: str = Field(..., description="Trạng thái diarization (ok/fallback/pending/failed)")
    summary: str = Field(
        ...,
        description="Trạng thái summary (pending/ready/failed/insufficient_content/disabled)",
    )

    model_config = ConfigDict(extra="forbid")


class SpeakerOut(BaseModel):
    """Thông tin người nói trong cuộc họp."""

    id: str = Field(..., description="UUID của speaker")
    meeting_id: str | None = Field(default=None, description="UUID của cuộc họp")
    label: str = Field(..., description="Nhãn thô từ diarization, ví dụ SPEAKER_00")
    default_name: str = Field(
        ..., description="Tên mặc định theo thứ tự xuất hiện, ví dụ Người nói 1"
    )
    display_name: str = Field(..., description="Tên hiển thị do người dùng đặt hoặc mặc định")
    is_edited: bool = Field(
        default=False,
        description="Cờ đánh dấu speaker đã được người dùng chỉnh sửa",
    )
    color_index: int = Field(default=0, description="Chỉ số màu phục vụ hiển thị UI")
    segment_count: int = Field(default=0, description="Tổng số đoạn nói")
    speaking_time_sec: float = Field(default=0.0, description="Tổng thời lượng nói tính bằng giây")
    version: int = Field(default=1, description="Phiên bản phục vụ optimistic locking")

    model_config = ConfigDict(extra="forbid")


class MeetingOut(BaseModel):
    """Schema thông tin Cuộc họp theo hợp đồng REST API."""

    id: str = Field(..., description="UUID của cuộc họp")
    title: str = Field(..., description="Tiêu đề cuộc họp")
    source: MeetingSource = Field(..., description="Nguồn audio (upload hoặc recording)")
    status: MeetingStatus = Field(..., description="Trạng thái xử lý tổng thể của cuộc họp")
    language: str = Field(default="vi", description="Ngôn ngữ chính (mặc định 'vi')")
    meeting_date: str | None = Field(
        default=None,
        description="Ngày diễn ra cuộc họp định dạng YYYY-MM-DD",
    )
    duration_sec: float | None = Field(default=None, description="Thời lượng audio tính bằng giây")
    num_speakers_hint: int | None = Field(
        default=None,
        description="Số lượng người nói gợi ý từ người dùng",
    )
    speaker_count: int | None = Field(
        default=None,
        description=(
            "Số người nói hệ thống phát hiện (sau diarization); null khi transcript chưa sẵn sàng"
        ),
    )
    audio: MeetingAudioOut = Field(..., description="Thông tin tệp âm thanh")
    artifacts: MeetingArtifactsOut = Field(..., description="Trạng thái các artifacts được sinh ra")
    warnings: list[str] = Field(default_factory=list, description="Danh sách các cảnh báo xử lý")
    latest_job_id: str | None = Field(default=None, description="UUID của job xử lý gần nhất")
    latest_job_status: JobStatus | None = Field(
        default=None, description="Trạng thái job xử lý gần nhất"
    )
    created_at: datetime | str = Field(..., description="Thời điểm tạo cuộc họp ISO 8601 UTC")
    updated_at: datetime | str = Field(..., description="Thời điểm cập nhật gần nhất ISO 8601 UTC")
    version: int = Field(default=1, description="Phiên bản phục vụ optimistic locking")
    access: MeetingAccess = Field(
        default="owner",
        description=(
            "Quyền của người đang đăng nhập: owner là chủ cuộc họp; "
            "viewer là người được chia sẻ, chỉ xem, nghe và xuất bản hiện tại"
        ),
    )
    owner_name: str | None = Field(
        default=None, description="Tên chủ cuộc họp khi access=viewer; null khi access=owner"
    )

    model_config = ConfigDict(extra="forbid")


class MeetingDetailOut(MeetingOut):
    """Schema chi tiết cuộc họp kèm job gần nhất và danh sách người nói."""

    latest_job: JobOut | None = Field(default=None, description="Chi tiết job xử lý gần nhất")
    speakers: list[SpeakerOut] = Field(default_factory=list, description="Danh sách người nói")

    model_config = ConfigDict(extra="forbid")


class MeetingListOut(BaseModel):
    """Danh sách cuộc họp có phân trang."""

    items: list[MeetingOut] = Field(..., description="Danh sách các cuộc họp")
    page: int = Field(..., description="Số thứ tự trang hiện tại (bắt đầu từ 1)")
    page_size: int = Field(..., description="Số lượng mục trên mỗi trang")
    total: int = Field(..., description="Tổng số cuộc họp thỏa mãn điều kiện lọc")

    model_config = ConfigDict(extra="forbid")


class MeetingCreateOut(BaseModel):
    """Kết quả tạo mới cuộc họp và job xử lý đi kèm."""

    meeting: MeetingOut = Field(..., description="Thông tin cuộc họp vừa tạo")
    job: JobOut = Field(..., description="Thông tin job xử lý được tạo đồng thời")

    model_config = ConfigDict(extra="forbid")


class MeetingPatch(BaseModel):
    """Schema cập nhật thông tin cuộc họp (tiêu đề)."""

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Tiêu đề cuộc họp (1-200 ký tự)",
    )
    version: int = Field(..., ge=1, description="Phiên bản hiện tại của cuộc họp ở client")

    model_config = ConfigDict(extra="forbid")
