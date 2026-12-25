# meeting_pipeline

Pipeline AI/Speech của *Vietnamese Meeting Minutes Assistant*. Owner: member C. Reviewer: member B.

Pipeline gồm 6 stage, chạy theo thứ tự:

```text
preprocess → vad → asr → diarize → merge → summarize
```

Package này không truy cập database hay HTTP. Worker của backend gọi pipeline, pipeline ghi kết quả ra file JSON trong thư mục làm việc của job.

## Trạng thái các stage

| Stage | Backend `real` | Task |
|---|---|---|
| `preprocess` | Đã có: ffprobe + ffmpeg → `audio.wav` 16 kHz mono, chọn file phát lại | AI-05 |
| `vad` | Đã có: Silero VAD (qua faster-whisper), gộp region, `NO_SPEECH_DETECTED` khi dưới 0.5 s lời nói | AI-06 |
| `asr` | Đã có: faster-whisper `large-v3-turbo` int8_float16 (ADR-0001) ghép với Gipformer (ADR-0005), chuẩn hóa timestamp, lọc hallucination; OOM là transient | AI-06 |
| `diarize` | Đã có: pyannote `community-1` (torch CPU), gợi ý số người nói, ghi RTTM; lỗi thì runner fallback 1 speaker | AI-07 |
| `merge` | Đã có: gán speaker cho từng word theo overlap lớn nhất, tách và gộp đoạn, cờ `overlap`/`low_confidence`, đánh số speaker theo thứ tự xuất hiện | AI-08 |
| `summarize` | Đã có: Claude API (`claude-opus-5-5`) hoặc Gemini API (`gemini-3.5-flash-lite`, free tier) qua `LLMProvider`, prompt `summary-v2`, hậu kiểm evidence, hạn chót, người nhận việc; mặc định tắt (`disabled`) | AI-09 |

Cả 6 stage đã có bản `real`. Dùng `PIPELINE_BACKEND=fake` để chạy trọn pipeline bằng dữ liệu mẫu, không cần model.

Stage dùng model (`vad`, `asr`, `diarize`) gọi model qua adapter trong `meeting_pipeline/engines/`, có bản fake cho test. Cài model thật bằng `uv sync --extra asr` (faster-whisper, cuBLAS, cuDNN; CI không cài). Biến môi trường của ASR, mặc định theo `docs/adr/0001-asr.md`: `ASR_MODEL` (`large-v3-turbo`), `ASR_COMPUTE_TYPE` (`int8_float16`), `ASR_DEVICE` (`cuda`), `ASR_BEAM_SIZE` (`5`).

Sau Whisper, `asr` ghép thêm kết quả của Gipformer (CPU, sherpa-onnx, cùng extra `asr`) để sửa từ tiếng Việt: Whisper giữ mốc thời gian, dấu câu, số và tên nước ngoài ([ADR-0005](../docs/adr/0005-dual-asr.md)). Gipformer lỗi hoặc chưa tải được thì chỉ dùng Whisper. Biến: `ASR_SECOND` (`gipformer`, hoặc `none` để tắt), `GIPFORMER_THREADS` (`4`). Model có giấy phép CC BY-NC 4.0: chỉ dùng phi thương mại.

Diarization cài bằng `uv sync --extra diarize` (bản CPU) hoặc `uv sync --extra diarize-gpu` (bản GPU, dùng torch CUDA 12 chung cuDNN với extra `asr`, AI-16). Model `pyannote/speaker-diarization-community-1` là model gated: tài khoản Hugging Face phải chấp nhận điều kiện, token lấy từ `HF_TOKEN` hoặc `hf auth login`. Biến: `DIARIZATION_MODEL`, `DIARIZATION_DEVICE` (`auto`).

Tải trước model vào cache (`HF_HOME`), kiểm token và quyền vào model gated: `uv run python -m meeting_pipeline download-models` (hoặc `../scripts/download_models.py`). Thêm `--check` để chỉ kiểm cache mà không tải, `--only asr` để chỉ tải Whisper và Gipformer (không cần token). Thiếu token, token sai hoặc chưa đồng ý điều kiện của model thì exit code 2 kèm hướng dẫn; thông điệp không chứa token.

Biến môi trường của `preprocess`: `PIPELINE_MIN_DURATION_SEC` (mặc định 1), `PIPELINE_MAX_DURATION_SEC` (mặc định 3600), `FFMPEG_BIN`, `FFPROBE_BIN`.

`merge` là pure function, không cần model: `stages/merge.py::merge(asr, diarization, audio)`. Các ngưỡng nằm trong `MergeConfig` và là giá trị khởi tạo, sẽ hiệu chỉnh sau benchmark AI-13. Output luôn thỏa bất biến của `transcript.schema.json`, kể cả khi ASR trả timestamp lệch (có property test bằng hypothesis).

### Tóm tắt bằng LLM (`summarize`)

`summarize` đọc transcript (bản đã sửa qua `transcript_override_path` nếu có), gọi LLM qua `meeting_pipeline/llm/` rồi hậu kiểm bản nháp trước khi ghi `summary.json`. Chỉ gửi **text** của transcript (kèm tên speaker, thời gian, ngày họp), không gửi audio.

| `LLM_PROVIDER` | Hành vi |
|---|---|
| không đặt, `disabled` | Không gọi LLM, không có request nào ra ngoài; `status=disabled` (PRIV-16) |
| `fake` | Bản nháp cố định, không gọi mạng (dev, CI, E2E) |
| `anthropic` | Claude API. Cài bằng `uv sync --extra llm`; credential do SDK tự tìm (`ANTHROPIC_API_KEY`). Không có credential thì cũng `disabled`, không gửi gì đi |
| `gemini` | Gemini API của Google. Cài bằng `uv sync --extra gemini`; key từ `GEMINI_API_KEY` (hoặc `GOOGLE_API_KEY`). Không có key thì cũng `disabled` |

Biến của provider `anthropic`: `LLM_MODEL` (`claude-opus-5-5`), `LLM_EFFORT` (`medium`), `LLM_TIMEOUT_SEC` (`180`), `LLM_MAX_RETRIES` (`2`, retry trong SDK, ngoài retry của job).

Biến của provider `gemini`: `LLM_MODEL` (`gemini-3.5-flash-lite`), `LLM_TIMEOUT_SEC` (`180`), `LLM_MAX_RETRIES` (`2`), `LLM_MAX_OUTPUT_TOKENS` (`16000`), `LLM_FALLBACK_MODELS` (`gemini-3.1-flash-lite,gemini-3.8-flash`; `none` để tắt). `LLM_MODEL` quá tải (408, 409, 429, 5xx, lỗi mạng) thì chuyển sang model dự phòng kế tiếp; model còn dự phòng phía sau chỉ được gọi một lần với nửa `LLM_TIMEOUT_SEC`, chỉ model cuối được SDK thử lại. Model chậm (`gemini-3.8-flash` từng mất 136 giây) thì tăng `LLM_TIMEOUT_SEC` hoặc đặt `LLM_FALLBACK_MODELS=none`; `summary.json` ghi model đã thật sự trả lời.

- Model mặc định `gemini-3.5-flash-lite` có free tier. Theo trang giá của Gemini API ngày 2026-12-09: `gemini-2.5-flash` đã deprecated và được chuyển sang `gemini-3.5-flash-lite`; `gemini-2.5-flash-lite` chỉ còn cho tài khoản đã dùng dòng 2.5. Các model free khác: `gemini-3.6-flash`, `gemini-3.8-flash` (đặt qua `LLM_MODEL`). Giới hạn free tier (RPM, RPD) tính theo project, xem trong Google AI Studio; mỗi cuộc họp chỉ gọi LLM một lần.
- Free tier: Google được dùng prompt và response để cải thiện sản phẩm. Transcript nhạy cảm thì dùng project trả phí (bật billing) hoặc để `disabled`.
- 429 (hết quota) là transient như mọi provider; hết quota ngày thì job thất bại sau các lần retry, chạy lại tóm tắt sau khi quota reset.
- `summary.json` ghi `model_version` mà Google trả về (model thật đã trả lời).

Bật Gemini khi chạy worker ngoài Docker: tạo key ở Google AI Studio, ghi vào `.env` ở gốc repo (file này không commit), rồi export trước khi chạy worker. Stage chạy trong subprocess và đọc biến môi trường của worker, không tự đọc `.env`.

```bash
uv --directory pipeline sync --inexact --extra gemini     # giữ các extra asr, diarize đã cài
# trong .env: LLM_PROVIDER=gemini và GEMINI_API_KEY=<key>
set -a; . ./.env; set +a
uv --directory backend run python -m app.worker.runner
```

- Transcript dưới 2 segment hoặc dưới 30 từ thì `insufficient_content`, không gọi LLM.
- Prompt `summary-v2` (`llm/prompts.py`; v2 đổi tên speaker chưa đặt tên từ "Speaker N" thành "Người nói N", trùng tên mặc định của backend) đặt transcript trong khối `<transcript>` và dặn model coi đó là dữ liệu, không làm theo lệnh nằm trong transcript. Output là structured output theo model Pydantic `SummaryDraft`.
- Hậu kiểm (`llm/postcheck.py`): bỏ evidence trỏ tới segment không tồn tại; mỗi ý chính và quyết định giữ tối đa 50 evidence theo thứ tự trong transcript (bằng giới hạn của `PUT /meetings/{id}/summary`, phần bỏ được đếm trong warning `SUMMARY_EVIDENCE_DROPPED`); action item không còn evidence hoặc bị bỏ hạn chót thì `needs_review=true`; `due_date` chỉ giữ khi có `due_date_text` và ngày họp; người nhận việc trùng tên speaker thì gắn `assignee_speaker_label`.
- Lỗi: 408, 409, 429, 5xx, timeout, lỗi mạng là transient `LLM_UNAVAILABLE`; 4xx khác là permanent `LLM_REQUEST_INVALID`; model từ chối, hết `max_tokens` hoặc output sai schema là `LLM_OUTPUT_INVALID`. Thông điệp lỗi và log không chứa prompt hay response.

## Cài đặt

Cần [uv](https://docs.astral.sh/uv/) và `ffmpeg`/`ffprobe` trong `PATH`.

```bash
cd pipeline
uv sync
```

## Chạy test

```bash
uv run pytest -m "not model"   # test chạy được trên CPU, không cần model thật
uv run ruff check . && uv run ruff format --check .
```

Test gắn marker `model` cần model thật hoặc GPU và chỉ chạy thủ công.

## Chạy một stage bằng CLI

Mỗi job có một thư mục làm việc chứa `job.json` (do worker ghi) và các artifact của từng stage.

```bash
# Ví dụ với fake pipeline, không cần model
mkdir -p /tmp/job1
cp ../contracts/fixtures/pipeline/job.json /tmp/job1/job.json
for s in preprocess vad asr diarize merge summarize; do
  PIPELINE_BACKEND=fake uv run python -m meeting_pipeline run-stage $s --workdir /tmp/job1
done
ls /tmp/job1   # preprocess.json vad.json asr.json diarization.json transcript.json summary.json
```

| Exit code | Ý nghĩa | Chi tiết |
|---|---|---|
| 0 | Thành công | Artifact `{stage}.json` đã được ghi atomic |
| 10 | Lỗi permanent | `<stage>.error.json`, không nên retry |
| 20 | Lỗi transient hoặc timeout | `<stage>.error.json`, có thể retry |

Stdout là các dòng JSON (`progress`, `notice`, `done`). Stderr là log kỹ thuật, không chứa transcript.

### Sự kiện stage (AI-18)

`meeting_pipeline.runner` ghi mỗi sự kiện qua logger `meeting_pipeline.runner` với `extra`, để formatter JSON của backend giữ được field:

| `event` | Khi nào | `status` |
|---|---|---|
| `stage_started` | trước khi chạy stage | `running` |
| `stage_finished` | stage xong | `succeeded`, `fallback` |
| `stage_skipped` | đã có checkpoint hợp lệ | `skipped` |
| `stage_failed` | stage lỗi (không tính hủy, không tính fallback) | `retry`, `failed` |
| `stage_fallback` | diarize lỗi ở lượt cuối, dùng 1 speaker | `fallback` |
| `llm_fallback` | Gemini quá tải, chuyển model (`from_model`, `to_model`, `http_status`) | |
| `inference_fallback` | server suy luận lỗi, chạy model tại chỗ (`error_code`) | |

Field: `event`, `job_id`, `meeting_id`, `stage`, `attempt`, và khi có thì `status`, `error_code`, `duration_sec`. Không ghi text transcript, tiêu đề, tên file hay đường dẫn tuyệt đối (PRIV-10); test canary ở `tests/unit/test_stage_events.py`.

### Fake pipeline

`PIPELINE_BACKEND=fake` dùng dữ liệu mẫu. Chọn kịch bản lỗi bằng `FAKE_SCENARIO`: `ok`, `slow`, `transient_once`, `permanent`, `timeout`, `no_speech`, `diarize_fail`, `summary_fail`, `summary_fail_once`, `summary_flaky`, `summary_disabled`. Mô tả chi tiết ở đầu file `meeting_pipeline/fake/stages.py`.

## Gọi pipeline từ worker (dành cho B)

```python
from meeting_pipeline.runner import run_job, overall_progress
from meeting_pipeline.schemas import JobSpec
from meeting_pipeline.errors import (
    PermanentPipelineError,
    TransientPipelineError,
    PipelineCancelledError,
)

spec = JobSpec(
    meeting_id=...,
    job_id=...,
    audio_path="/data/audio/<id>/original.webm",
    attempt=job.attempt,
    max_attempts=job.max_attempts,
)
try:
    outcome = run_job(
        spec,
        workdir=Path(f"/data/artifacts/{meeting_id}/{job_id}"),
        on_progress=lambda stage, v: save_progress(stage, overall_progress(stage, v)),
        on_stage_done=lambda stage, path: persist(stage, path),  # idempotent theo (job_id, stage)
        is_cancelled=lambda: job_was_cancelled(job_id),
        on_heartbeat=lambda: extend_lease(job_id),  # ít nhất mỗi heartbeat_sec (15 s)
    )
except TransientPipelineError:  # gồm StageTimeoutError: lên lịch retry
    ...
except PermanentPipelineError:  # failed ngay
    ...
except PipelineCancelledError:
    ...
```

- Mặc định (`PIPELINE_RESIDENT=1`) các stage chạy trong một tiến trình con sống lâu (`serve-stages`, `stage_host.py`), nên Whisper và pyannote chỉ nạp một lần cho nhiều job. Quá timeout, bị hủy, hết VRAM hay tiến trình chết thì kill cả process group, stage sau khởi động tiến trình mới. `PIPELINE_RESIDENT=0`: mỗi stage một subprocess, trả lại RAM và VRAM ngay khi xong.
- `warm_up(backend=..., env=...)` nạp sẵn model vào tiến trình đó, chờ tới khi xong và ghi event `model_warm_up` (`loading`, rồi `ready` hoặc `failed`). `backend`, `env` phải giống lúc gọi `run_job()`. Worker gọi ở nền khi `PIPELINE_WARM_UP=1` (`scripts/demo_local.sh` tự bật); job tới giữa chừng thì chờ và vẫn gửi heartbeat. Nạp sẵn lỗi thì job tự nạp như cũ.
- Có `INFERENCE_URL` thì `asr` và `diarize` gọi server suy luận (`engines/remote.py`, `inference/server.py`), server lỗi thì chạy tại chỗ. Thuê GPU: [docs/deploy/vast.md](../docs/deploy/vast.md).
- Timeout của stage = `base_sec + per_audio_sec × thời lượng audio`, hiệu chỉnh từ benchmark (`runner.py`, bảng `CPU_TIMEOUTS` và `GPU_TIMEOUTS`). `asr` và `diarize` dùng bảng GPU khi `ASR_DEVICE=cuda` (`DIARIZATION_DEVICE=auto` theo `ASR_DEVICE`), ngược lại dùng bảng CPU. Máy chậm hơn máy đã đo thì đặt `PIPELINE_TIMEOUT_SCALE` (1 đến 10). Mặc định `TimeoutPolicy()` là bảng CPU.
- Subprocess dùng interpreter của người gọi. Đặt `PIPELINE_PYTHON` để chạy stage bằng một venv khác (ví dụ venv của pipeline có extra `asr`, `diarize`, trong khi worker chạy bằng venv của backend). Trỏ tới file không chạy được thì `run_job()` báo lỗi permanent `INTERNAL_ERROR`. Image worker dùng cách này (`infra/docker/README.md`).
- `on_heartbeat` được gọi ngay khi bắt đầu, sau đó ít nhất mỗi `heartbeat_sec` (mặc định 15 s), kể cả khi một stage chạy nhiều phút không báo progress. Dùng để gia hạn lease (BE-08).
- `is_cancelled` được kiểm trước mỗi stage và khoảng mỗi giây (`CANCEL_POLL_SEC`) trong lúc stage chạy. Bị hủy thì kill stage trong khoảng 1 s và raise `PipelineCancelledError`, không ghi artifact dở dang, không fallback kể cả ở `diarize`. Chạy lại cùng `workdir` thì tiếp tục từ checkpoint.
- Callback nào ném lỗi (ví dụ mất kết nối DB) thì stage đang chạy bị kill, rồi lỗi được raise lại cho worker.
- Retry dùng lại cùng `workdir`: stage đã có artifact hợp lệ được bỏ qua, nhưng `on_stage_done` vẫn được gọi lại.
- Diarization lỗi ở lượt cuối (hoặc lỗi permanent) thì fallback 1 speaker, có warning `DIARIZATION_FALLBACK`.
- `from_stage="summarize"` cùng `transcript_override_path` chỉ chạy lại summarize, không chạy lại ASR.
- Mọi callback được gọi trên thread của người gọi `run_job()`.

## Contracts

Schema JSON và fixtures trong `contracts/pipeline/` được sinh từ `meeting_pipeline/schemas.py`:

```bash
uv run python -m meeting_pipeline export-contracts          # sinh lại
uv run python -m meeting_pipeline export-contracts --check  # kiểm drift
```

## Cấu trúc

```text
pipeline/
├── meeting_pipeline/   # package chính
└── tests/
    ├── unit/           # logic thuần, chạy nhanh
    ├── edge/           # audio edge case sinh bằng ffmpeg
    └── model/          # cần model thật, chạy thủ công
```
