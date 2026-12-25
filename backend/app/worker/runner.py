"""Bộ điều phối chạy pipeline và xử lý Job cho Worker (BE-06).

Tuân thủ nghiêm ngặt ranh giới module:
- Chỉ worker được import `meeting_pipeline`.
- Chỉ sử dụng `run_job`, `warm_up`, `JobSpec`, `Stage`, `overall_progress`
  và các exception từ `meeting_pipeline.errors`.
- Cập nhật tiến độ `stage` và `progress` vào DB tối đa 1 lần mỗi giây (throttling),
  riêng lúc sang stage mới và lúc stage xong thì ghi ngay.
"""

import contextlib
import logging
import os
import shutil
import threading
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

from meeting_pipeline.errors import (
    PermanentPipelineError,
    PipelineCancelledError,
    PipelineError,
    TransientPipelineError,
)
from meeting_pipeline.runner import Stage, overall_progress, run_job, warm_up
from meeting_pipeline.schemas import JobSpec, Transcript
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.metrics import PIPELINE_STAGE_DURATION_SECONDS
from app.db.models.ai_output import AIOutput
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.transcript import Segment, Speaker
from app.services.retention import is_audio_retention_expired, run_retention_cleanup
from app.services.storage import Storage
from app.worker.persister import SummaryLockTimeoutError, persist_summary, persist_transcript
from app.worker.queue import (
    JobClaim,
    JobStatus,
    claim_job,
    complete_job,
    fail_job,
    lock_job_claim,
    schedule_retry,
    transition_job_status,
)
from app.worker.reaper import (
    DEFAULT_LEASE_SEC,
    DEFAULT_REAPER_INTERVAL_SEC,
    LeaseLostError,
    heartbeat_job,
    reap_expired_jobs,
    release_job_on_sigterm,
)
from app.worker.retry import compute_backoff_delay

logger = logging.getLogger("backend.worker")

PROGRESS_THROTTLE_SEC = 1.0
DEFAULT_CLEANUP_INTERVAL_SEC = 3600.0


def _pipeline_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Biến môi trường gửi cho pipeline.

    Nạp sẵn model và chạy job phải dùng cùng một bộ: env khác nhau thì pipeline mở host mới,
    model vừa nạp bị bỏ.
    """
    return {"PIPELINE_MAX_DURATION_SEC": str(get_settings().MAX_DURATION_SEC), **(env or {})}


def export_transcript_override(db: Session, meeting: Meeting, workdir: Path) -> Path:
    """Xuất transcript hiện tại trong DB thành file JSON theo transcript.schema.json.

    Dùng cho stage summarize khi chạy lại từ transcript đã được người dùng chỉnh sửa.
    """
    # 1. Lấy thông tin audio, models, diarization_status từ ai_outputs của stage merge
    ai_output = (
        db.execute(
            select(AIOutput)
            .where(
                AIOutput.meeting_id == meeting.id,
                AIOutput.stage == "merge",
            )
            .order_by(AIOutput.created_at.desc())
        )
        .scalars()
        .first()
    )

    merge_payload = ai_output.payload if ai_output and isinstance(ai_output.payload, dict) else {}

    # 2. Lấy danh sách segments và speakers từ DB
    segments_db = (
        db.execute(select(Segment).where(Segment.meeting_id == meeting.id).order_by(Segment.idx))
        .scalars()
        .all()
    )

    speakers_db = (
        db.execute(select(Speaker).where(Speaker.meeting_id == meeting.id)).scalars().all()
    )
    speaker_map = {spk.id: spk for spk in speakers_db}

    # Tính duration_sec an toàn
    max_seg_end = max((seg.end_sec for seg in segments_db), default=0.0)
    base_duration = float(meeting.duration_sec or 0.0)
    duration_sec = max(base_duration, max_seg_end + 1.0, 1.0)

    audio_info = merge_payload.get("audio") or {
        "duration_sec": duration_sec,
        "sample_rate": 16000,
        "channels": 1,
    }
    if audio_info.get("duration_sec", 0.0) < max_seg_end:
        audio_info["duration_sec"] = max_seg_end + 1.0

    models_info = merge_payload.get("models") or {
        "asr": "whisper",
        "diarization": "pyannote",
    }
    diarization_status = merge_payload.get("diarization_status", "ok")
    warnings_info = merge_payload.get("warnings", [])

    # Tính first_start_sec cho mỗi speaker
    speaker_first_start: dict[str, float] = {}
    for seg in segments_db:
        if seg.speaker_id and seg.speaker_id not in speaker_first_start:
            speaker_first_start[seg.speaker_id] = seg.start_sec

    # Danh sách speakers kèm display_name
    speakers_list = []
    for spk in speakers_db:
        speakers_list.append(
            {
                "label": spk.label,
                "first_start_sec": speaker_first_start.get(spk.id, 0.0),
                "display_name": spk.display_name,
            }
        )

    # Danh sách segments kèm text và speaker đã sửa
    segments_list = []
    for seg in segments_db:
        spk_obj = speaker_map.get(seg.speaker_id) if seg.speaker_id else None
        speaker_label = spk_obj.label if spk_obj else None

        flags: list[str] = []
        if isinstance(seg.flags, dict):
            flags = list(seg.flags.get("flags", []))
        elif isinstance(seg.flags, list):
            flags = list(seg.flags)

        orig_words: list[dict] = []
        if merge_payload and "segments" in merge_payload:
            orig_segs = merge_payload["segments"]
            if 0 <= seg.idx < len(orig_segs) and isinstance(orig_segs[seg.idx], dict):
                orig_words = orig_segs[seg.idx].get("words", [])

        segments_list.append(
            {
                "index": seg.idx,
                "start_sec": seg.start_sec,
                "end_sec": seg.end_sec,
                "speaker_label": speaker_label,
                "text": seg.text,
                "confidence": seg.confidence,
                "flags": flags,
                "words": orig_words,
            }
        )

    # Gắn cờ overlap nếu có đoạn nào chồng lấn để đảm bảo bất biến của schema
    for prev, cur in zip(segments_list, segments_list[1:], strict=False):
        if cur["start_sec"] < prev["end_sec"]:
            if "overlap" not in prev["flags"]:
                prev["flags"].append("overlap")
            if "overlap" not in cur["flags"]:
                cur["flags"].append("overlap")

    transcript_dict = {
        "schema_version": "1.0",
        "audio": audio_info,
        "models": models_info,
        "diarization_status": diarization_status,
        "speakers": speakers_list,
        "segments": segments_list,
        "warnings": warnings_info,
    }

    transcript_obj = Transcript.model_validate(transcript_dict)
    override_path = workdir / "transcript_override.json"
    override_path.write_text(transcript_obj.model_dump_json(indent=2), encoding="utf-8")
    return override_path


def process_job(
    db: Session,
    job: Job,
    storage: Storage,
    backend: str | None = None,
    on_stage_done_callback: Callable[[Stage, Path], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    sigterm_check: Callable[[], bool] | None = None,
    heartbeat_sec: float = 15.0,
    clock: Callable[[], datetime] | None = None,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
) -> Job:
    """Thực thi pipeline cho một Job đã được claim."""
    claim = JobClaim(job.id, job.locked_by, job.claim_id)
    meeting_id = job.meeting_id
    attempt = job.attempt
    try:
        return _process_job(
            db,
            job,
            storage,
            claim,
            backend,
            on_stage_done_callback,
            is_cancelled,
            sigterm_check,
            heartbeat_sec,
            clock,
            now,
            env,
        )
    except LeaseLostError:
        db.rollback()
        logger.warning(
            "Worker %s đã mất lease cho job %s.",
            claim.worker_id,
            claim.job_id,
            extra={
                "event": "job_lease_lost",
                "job_id": claim.job_id,
                "meeting_id": meeting_id,
                "worker_id": claim.worker_id,
                "claim_id": claim.claim_id,
                "attempt": attempt,
                "error_code": "LEASE_TIMEOUT",
                "status": "lease_lost",
            },
        )
        return job


def _process_job(
    db: Session,
    job: Job,
    storage: Storage,
    claim: JobClaim,
    backend: str | None,
    on_stage_done_callback: Callable[[Stage, Path], None] | None,
    is_cancelled: Callable[[], bool] | None,
    sigterm_check: Callable[[], bool] | None,
    heartbeat_sec: float,
    clock: Callable[[], datetime] | None,
    now: datetime | None,
    env: Mapping[str, str] | None,
) -> Job:

    def get_now() -> datetime:
        if clock is not None:
            return clock()
        if now is not None:
            return now
        return datetime.now(UTC)

    last_cancel_db_check = 0.0
    cached_db_cancelled = False
    job_id = claim.job_id
    current_worker_id = claim.worker_id

    def database_cancelled(*, lock: bool = False) -> bool:
        statement = select(Job.status).where(Job.id == job_id)
        if lock:
            statement = statement.with_for_update()
        return db.scalar(statement.execution_options(autoflush=False)) in (
            None,
            JobStatus.CANCELLED.value,
        )

    def check_cancelled() -> bool:
        nonlocal last_cancel_db_check, cached_db_cancelled
        if cached_db_cancelled:
            return True
        if sigterm_check and sigterm_check():
            return True
        if is_cancelled and is_cancelled():
            return True

        now_m = time.monotonic()
        if now_m - last_cancel_db_check >= 1.0:
            last_cancel_db_check = now_m
            try:
                if database_cancelled():
                    cached_db_cancelled = True
                    return True
            except Exception:
                pass
        return False

    def handle_heartbeat() -> None:
        heartbeat_job(
            db,
            job,
            lease_duration_sec=DEFAULT_LEASE_SEC,
            now=get_now(),
            claim=claim,
        )

    meeting = db.get(Meeting, job.meeting_id)
    if meeting is None:
        fail_job(
            db,
            job,
            error_code="MEETING_NOT_FOUND",
            error_message="Không tìm thấy cuộc họp",
            now=get_now(),
            claim=claim,
        )
        return job

    previous_status = meeting.status
    had_transcript = previous_status in {"ready", "partial"} and (
        db.execute(
            select(Segment.id).where(Segment.meeting_id == meeting.id).limit(1)
        ).scalar_one_or_none()
        is not None
    )
    transcript_written = False

    def finish_failed_job(
        error_code: str, error_message: str, failed_stage: Stage | None, at: datetime
    ) -> None:
        fail_job(db, job, error_code, error_message, now=at, claim=claim, commit=False)
        # Giữ transcript đã có khi lần chạy lại hỏng trước khi ghi transcript mới.
        if had_transcript and not transcript_written and previous_status in {"ready", "partial"}:
            meeting.status = previous_status
        elif failed_stage == Stage.SUMMARIZE:
            meeting.status = "partial"
        else:
            meeting.status = "failed"
        meeting.updated_at = at
        db.commit()

    pipeline_backend = backend if backend is not None else os.getenv("PIPELINE_BACKEND")

    # Xác định đường dẫn audio gốc
    audio_file = storage.resolve_audio_file(meeting.id, meeting.audio_path)
    if audio_file is None and job.from_stage != Stage.SUMMARIZE.value:
        current_time = get_now()
        if is_audio_retention_expired(meeting.retention_until, now=current_time):
            error_code = "AUDIO_EXPIRED"
            error_message = "Tệp âm thanh đã hết hạn lưu trữ và đã được dọn dẹp."
        else:
            error_code = "AUDIO_NOT_FOUND"
            error_message = "Không tìm thấy tệp âm thanh trên hệ thống lưu trữ."
        finish_failed_job(error_code, error_message, None, current_time)
        return job

    settings = get_settings()

    # Thư mục workdir chứa artifacts
    base_storage_dir = getattr(storage, "base_dir", None) or settings.STORAGE_DIR
    workdir = Path(base_storage_dir) / "artifacts" / meeting.id / job.id
    workdir.mkdir(parents=True, exist_ok=True)

    from_stage_val: Stage | None = None
    if job.from_stage:
        try:
            from_stage_val = Stage(job.from_stage)
        except ValueError:
            from_stage_val = None

    transcript_override_path: str | None = None
    if from_stage_val is Stage.SUMMARIZE:
        override_file = export_transcript_override(db, meeting, workdir)
        transcript_override_path = str(override_file.resolve())

    spec = JobSpec(
        meeting_id=meeting.id,
        job_id=job.id,
        # Chạy lại summarize chỉ dùng transcript; không cần audio đã bị retention xóa.
        audio_path=str((audio_file or workdir / "audio-unavailable.wav").resolve()),
        from_stage=from_stage_val,
        transcript_override_path=transcript_override_path,
        num_speakers_hint=meeting.num_speakers_hint,
        meeting_date=meeting.meeting_date,
        language="vi",
        attempt=job.attempt,
        max_attempts=job.max_attempts,
    )

    pipeline_env = _pipeline_env(env)

    if previous_status not in {"ready", "partial"}:
        # Chưa có kết quả: rời hàng đợi thì cuộc họp là đang xử lý, không còn chờ (ADR 0004).
        db.execute(
            update(Meeting)
            .where(Meeting.id == meeting.id, Meeting.status == previous_status)
            .values(status="processing", updated_at=get_now())
        )
        db.commit()

    last_db_update = 0.0
    last_stage: Stage | None = None

    def handle_progress(stage: Stage, value: float) -> None:
        nonlocal last_db_update, last_stage
        now_ts = time.monotonic()
        # Chỉ ghi DB tối đa 1 lần mỗi giây, trừ lúc sang stage mới và lúc stage xong. Tín hiệu
        # đầu của stage tới ngay sau tín hiệu xong của stage trước; diarize không báo lại cho
        # tới gần cuối, nên bỏ nó thì người dùng thấy sai bước suốt thời gian diarize chạy.
        if stage != last_stage or now_ts - last_db_update >= PROGRESS_THROTTLE_SEC or value >= 1.0:
            # Không bao giờ ghi giá trị nhỏ hơn tiến độ đã có (BE-17): job chạy lại từ
            # stage giữa khởi tạo ở from_idx/6, retry đi lại stage đã qua.
            calc_progress = max(overall_progress(stage, value), job.progress or 0.0)
            stages = dict(job.stage_status or {})
            stages[stage.value] = "running" if value < 1.0 else "succeeded"

            cur_time = get_now()
            res = db.execute(
                update(Job)
                .where(claim.matches())
                .values(
                    stage=stage.value,
                    progress=calc_progress,
                    stage_status=stages,
                    heartbeat_at=cur_time,
                    locked_until=cur_time + timedelta(seconds=DEFAULT_LEASE_SEC),
                    updated_at=cur_time,
                )
            )
            if res.rowcount == 0:
                db.rollback()
                logger.warning(
                    "Job %s đã mất lease khi cập nhật tiến độ (worker=%s). Dừng job.",
                    job.id,
                    current_worker_id,
                )
                raise LeaseLostError(f"Lease for job {job.id} was lost during progress update")

            db.commit()
            last_db_update = now_ts
            last_stage = stage

    def handle_stage_done(stage: Stage, artifact_file: Path) -> None:
        nonlocal transcript_written
        # Đồng bộ với thao tác hủy job trước khi xóa và bỏ qua cache kiểm tra định kỳ.
        if stage in (Stage.MERGE, Stage.SUMMARIZE) and database_cancelled(lock=True):
            raise PipelineCancelledError(stage)
        if stage == Stage.MERGE:
            lock_job_claim(db, claim)
            persist_transcript(
                db,
                meeting_id=meeting.id,
                job_id=job_id,
                artifact_path=artifact_file,
            )
            transcript_written = True
        elif stage == Stage.SUMMARIZE:
            lock_job_claim(db, claim)
            persist_summary(
                db,
                meeting_id=meeting.id,
                job_id=job_id,
                artifact_path=artifact_file,
            )
        if on_stage_done_callback:
            on_stage_done_callback(stage, artifact_file)

    try:
        outcome = run_job(
            spec,
            workdir=workdir,
            on_progress=handle_progress,
            on_stage_done=handle_stage_done,
            is_cancelled=check_cancelled,
            on_heartbeat=handle_heartbeat,
            heartbeat_sec=heartbeat_sec,
            backend=pipeline_backend,
            env=pipeline_env,
        )
        if database_cancelled(lock=True):
            raise PipelineCancelledError()

        merged_stages = dict(job.stage_status or {})
        for k, v in outcome.stage_status.items():
            merged_stages[k.value] = v
        job.stage_status = merged_stages

        if outcome.timings:
            for stg, duration in outcome.timings.items():
                stg_name = stg.value if hasattr(stg, "value") else str(stg)
                PIPELINE_STAGE_DURATION_SECONDS.labels(stage=stg_name).observe(duration)

        finished_at = get_now()
        complete_job(db, job, now=finished_at, claim=claim, commit=False)
        meeting.status = "ready"
        meeting.updated_at = finished_at
        db.commit()
        logger.info(
            "Job %s đã hoàn thành thành công",
            job.id,
            extra={
                "event": "job_succeeded",
                "job_id": job.id,
                "meeting_id": job.meeting_id,
                "worker_id": current_worker_id,
                "claim_id": claim.claim_id,
                "stage": job.stage,
                "attempt": job.attempt,
                "status": "succeeded",
            },
        )

    except PermanentPipelineError as err:
        finish_failed_job(err.code.value, err.message, err.stage, get_now())
        logger.error(
            "Job %s gặp lỗi vĩnh viễn (mã lỗi=%s, stage=%s)",
            job.id,
            err.code.value,
            err.stage.value if err.stage else job.stage,
            extra={
                "event": "job_failed",
                "job_id": job.id,
                "meeting_id": job.meeting_id,
                "worker_id": current_worker_id,
                "stage": err.stage.value if err.stage else job.stage,
                "attempt": job.attempt,
                "error_code": err.code.value,
                "status": "failed",
            },
        )
    except (TransientPipelineError, SummaryLockTimeoutError) as err:
        error_code = str(err.code)
        current_time = get_now()
        if job.can_retry:
            attempt = job.attempt
            delay_sec = compute_backoff_delay(attempt)
            next_run = current_time + timedelta(seconds=delay_sec)
            schedule_retry(
                db,
                job,
                next_run_at=next_run,
                error_code=error_code,
                error_message=err.message,
                now=current_time,
                claim=claim,
            )
            logger.warning(
                "Job %s gặp lỗi tạm thời (mã lỗi=%s, attempt=%d/%d), lên lịch retry sau %ds",
                job.id,
                error_code,
                attempt,
                job.max_attempts,
                delay_sec,
                extra={
                    "event": "job_retry_scheduled",
                    "job_id": job.id,
                    "meeting_id": job.meeting_id,
                    "worker_id": current_worker_id,
                    "stage": err.stage.value if err.stage else job.stage,
                    "attempt": attempt,
                    "error_code": error_code,
                    "status": "retry_scheduled",
                },
            )
        else:
            finish_failed_job(error_code, err.message, err.stage, current_time)
            logger.error(
                "Job %s thất bại vĩnh viễn sau %d lần thử (mã lỗi=%s)",
                job.id,
                job.max_attempts,
                error_code,
                extra={
                    "event": "job_failed",
                    "job_id": job.id,
                    "meeting_id": job.meeting_id,
                    "worker_id": current_worker_id,
                    "stage": err.stage.value if err.stage else job.stage,
                    "attempt": job.attempt,
                    "error_code": error_code,
                    "status": "failed",
                },
            )
    except PipelineCancelledError:
        existing_job = db.scalar(
            select(Job)
            .where(Job.id == job_id)
            .execution_options(autoflush=False, populate_existing=True)
        )
        if existing_job is not None and existing_job.status != JobStatus.CANCELLED.value:
            if sigterm_check and sigterm_check():
                release_job_on_sigterm(db, existing_job, now=get_now(), claim=claim)
                return job
            lock_job_claim(db, claim)
            transition_job_status(existing_job, JobStatus.CANCELLED, now=get_now())
            db.commit()
        else:
            db.rollback()
        logger.info("Job %s đã bị hủy", job_id)
        if workdir.exists():
            shutil.rmtree(workdir, ignore_errors=True)
        with contextlib.suppress(OSError):
            workdir.parent.rmdir()

    except PipelineError as err:
        error_code_val = err.code.value if hasattr(err, "code") else "INTERNAL_ERROR"
        stage_val = getattr(err, "stage", None)
        finish_failed_job(error_code_val, err.message, stage_val, get_now())
        logger.error(
            "Job %s gặp lỗi pipeline (mã lỗi=%s)",
            job.id,
            error_code_val,
            extra={
                "event": "job_failed",
                "job_id": job.id,
                "meeting_id": job.meeting_id,
                "worker_id": current_worker_id,
                "stage": stage_val.value if stage_val else job.stage,
                "attempt": job.attempt,
                "error_code": error_code_val,
                "status": "failed",
            },
        )

    return job


def run_worker_once(
    db: Session,
    storage: Storage,
    worker_id: str = "worker-default",
    backend: str | None = None,
    on_stage_done_callback: Callable[[Stage, Path], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    sigterm_check: Callable[[], bool] | None = None,
    heartbeat_sec: float = 15.0,
    clock: Callable[[], datetime] | None = None,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
) -> bool:
    """Claim một job từ hàng đợi và thực thi tiến trình xử lý.

    Returns:
        True nếu đã claim và xử lý 1 job; False nếu hàng đợi rỗng.
    """
    job = claim_job(db, worker_id=worker_id, now=now or (clock() if clock else None))
    if job is None:
        return False

    logger.info(
        "Worker %s đã claim job %s",
        worker_id,
        job.id,
        extra={
            "event": "job_claimed",
            "job_id": job.id,
            "meeting_id": job.meeting_id,
            "worker_id": worker_id,
            "claim_id": job.claim_id,
            "stage": job.stage,
            "attempt": job.attempt,
            "status": "running",
        },
    )

    process_job(
        db,
        job,
        storage=storage,
        backend=backend,
        on_stage_done_callback=on_stage_done_callback,
        is_cancelled=is_cancelled,
        sigterm_check=sigterm_check,
        heartbeat_sec=heartbeat_sec,
        clock=clock,
        now=now,
        env=env,
    )
    return True


def run_worker_loop(
    poll_interval_sec: float = 2.0,
    worker_id: str | None = None,
    backend: str | None = None,
    reaper_interval_sec: float = DEFAULT_REAPER_INTERVAL_SEC,
    cleanup_interval_sec: float = DEFAULT_CLEANUP_INTERVAL_SEC,
) -> None:
    """Vòng lặp thực thi của Worker: định kỳ claim job, chạy pipeline và quét reaper."""
    import signal

    from app.db.session import get_session_factory
    from app.services.storage import get_storage

    setup_logging()
    w_id = worker_id or f"worker-{os.getpid()}"
    storage = get_storage()
    session_factory = get_session_factory()
    configured_backend = backend or os.getenv("PIPELINE_BACKEND") or "real"
    logger.info(
        "Khởi động worker loop %s (poll_interval=%ss, backend=%s)",
        w_id,
        poll_interval_sec,
        configured_backend,
    )

    running = True
    sigterm_received = False

    def _handle_signal(sig, frame):
        nonlocal running, sigterm_received
        logger.info("Worker %s nhận tín hiệu dừng (%s), đang tắt...", w_id, sig)
        running = False
        sigterm_received = True

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    # Nạp ở nền: job tới trước khi nạp xong vẫn được nhận, chờ trong pipeline và giữ lease.
    if os.getenv("PIPELINE_WARM_UP", "0").strip() == "1" and configured_backend == "real":
        threading.Thread(
            target=warm_up,
            kwargs={"backend": backend or os.getenv("PIPELINE_BACKEND"), "env": _pipeline_env()},
            daemon=True,
            name="model-warm-up",
        ).start()

    last_reaper_run = 0.0
    last_cleanup_run = 0.0

    while running:
        with session_factory() as db:
            now_mono = time.monotonic()
            if now_mono - last_reaper_run >= reaper_interval_sec:
                try:
                    with session_factory() as maintenance_db:
                        reaped = reap_expired_jobs(maintenance_db)
                    if reaped:
                        logger.info("Reaper đã thu hồi %d job hết hạn", len(reaped))
                except Exception as e:
                    logger.error(
                        "Lỗi khi chạy reaper trong worker",
                        extra={
                            "event": "worker_reaper_error",
                            "worker_id": w_id,
                            "exception_type": type(e).__name__,
                        },
                    )
                last_reaper_run = now_mono

            if now_mono - last_cleanup_run >= cleanup_interval_sec:
                try:
                    with session_factory() as maintenance_db:
                        cleanup_res = run_retention_cleanup(maintenance_db, storage=storage)
                    if cleanup_res.file_cleanup_failures:
                        logger.warning(
                            "Cleanup chưa hoàn tất: %d mục còn lỗi tệp",
                            cleanup_res.file_cleanup_failures,
                            extra={"event": "retention_incomplete"},
                        )
                    if (
                        cleanup_res.audio_expired_meetings > 0
                        or cleanup_res.operational_keys_cleaned > 0
                        or cleanup_res.failed_uploads_cleaned > 0
                    ):
                        logger.info(
                            "Cleanup đã dọn dẹp: %d cuộc họp hết hạn audio, "
                            "%d idempotency_keys, %d lượt tải lên lỗi",
                            cleanup_res.audio_expired_meetings,
                            cleanup_res.operational_keys_cleaned,
                            cleanup_res.failed_uploads_cleaned,
                        )
                except Exception as e:
                    logger.error(
                        "Lỗi khi chạy cleanup trong worker",
                        extra={
                            "event": "worker_cleanup_error",
                            "worker_id": w_id,
                            "exception_type": type(e).__name__,
                        },
                    )
                last_cleanup_run = now_mono

            try:
                processed = run_worker_once(
                    db,
                    storage=storage,
                    worker_id=w_id,
                    backend=backend,
                    sigterm_check=lambda: sigterm_received,
                )
                if not processed and running:
                    time.sleep(poll_interval_sec)
            except Exception as e:
                logger.error(
                    "Lỗi không mong muốn trong worker loop",
                    extra={
                        "event": "worker_loop_error",
                        "worker_id": w_id,
                        "exception_type": type(e).__name__,
                    },
                )
                if running:
                    time.sleep(poll_interval_sec)


if __name__ == "__main__":
    setup_logging()
    run_worker_loop()
