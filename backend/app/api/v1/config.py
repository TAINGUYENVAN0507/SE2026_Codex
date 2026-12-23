"""Router cho cấu hình hệ thống (Config)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.schemas.config import ConfigOut
from app.services.audio_validator import SUPPORTED_EXTENSIONS
from app.services.export import FORMATS

router = APIRouter(prefix="/config", tags=["Config"])


@router.get(
    "",
    response_model=ConfigOut,
    status_code=status.HTTP_200_OK,
    summary="Lấy cấu hình hệ thống",
)
def get_config(settings: Annotated[Settings, Depends(get_settings)]) -> ConfigOut:
    """Trả về cấu hình hệ thống cho frontend (giới hạn upload, thời lượng, formats)."""
    return ConfigOut(
        max_upload_mb=settings.MAX_UPLOAD_MB,
        max_duration_sec=settings.MAX_DURATION_SEC,
        allowed_extensions=sorted(f".{ext}" for ext in SUPPORTED_EXTENSIONS),
        export_formats=list(FORMATS),
        llm_enabled=settings.WORKER_SUMMARIZATION_ENABLED,
        registration_enabled=settings.ALLOW_REGISTRATION,
    )
