# Gemini dự phòng, model thường trú, suy luận từ xa — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:**
- Tóm tắt không mất khi Gemini quá tải.
- Model không phải nạp lại ở mỗi job.
- Worker ở máy nhà có thể đẩy ASR và diarization sang server suy luận thuê trên vast.ai, và tự chạy local khi remote lỗi.

**Architecture:**
- `GeminiProvider` thử lần lượt một chuỗi model.
- Runner giữ một tiến trình con sống lâu (`serve-stages`) thay cho mỗi stage một subprocess. Engine cache model trong tiến trình đó.
- Server FastAPI (`serve-inference`) bọc engine thật.
- Engine `RemoteAsr`/`RemoteDiarizer` gọi server qua HTTP, có fallback local.
- Image `inference` (CUDA, Whisper tải sẵn, cloudflared) được CD đẩy lên GHCR và Docker Hub.

**Tech Stack:** Python 3.12, uv, faster-whisper, pyannote 4, google-genai, FastAPI + uvicorn (extra mới), stdlib `urllib`, Docker, GitHub Actions, vastai CLI.

**Spec:** `docs/superpowers/specs/2026-12-17-remote-inference-design.md`

## Global Constraints

- `LLM_FALLBACK_MODELS` mặc định `gemini-3.1-flash-lite,gemini-2.5-flash`. Rỗng thì dùng mặc định, `none` thì tắt.
- `PIPELINE_RESIDENT` mặc định `1`; `0` dùng lại cách cũ, mỗi stage một subprocess.
- Server: `INFERENCE_TOKEN` dài ít nhất 32 ký tự, nếu không thì không khởi động. Body tối đa 250 MB. Mỗi lúc chỉ xử lý 1 request trên GPU. Cổng mặc định 8100.
- Client:
  - `INFERENCE_URL` rỗng thì chạy local.
  - `INFERENCE_TIMEOUT_SEC` mặc định 900.
  - `INFERENCE_FALLBACK_LOCAL` mặc định 1.
  - Tên model khi chạy remote có tiền tố `remote:`.
- Không log nội dung audio, transcript, prompt hay token. Log chỉ có mã lỗi, kích thước và thời gian (PRIV-10).
- Không đóng pyannote vào image. Không để secret trong image, template hay repo.
- Comment và docstring viết tiếng Việt như code hiện có. Commit theo conventional commits.

## Review Focus

1. Server tắt giữa job (connection refused, hoặc reset giữa response): job vẫn xong nhờ local. Test ở Task 5.
2. Host thường trú bị kill khi timeout hoặc hủy: stage sau và job sau vẫn chạy, vì host được khởi động lại. Test ở Task 3.
3. Env khác nhau giữa các job (ví dụ `FAKE_SCENARIO` trong test, hoặc đổi `.env`): host phải khởi động lại, không dùng env cũ. Test ở Task 3.
4. Token sai hoặc thiếu ở client: fallback local và log lý do, không treo. Server trả 401 mà không lộ token. Test ở Task 4 và Task 5.
5. Model dự phòng không tồn tại (404): bỏ qua, thử model kế. Key sai (401/403): dừng ngay. Test ở Task 1.

---

### Task 1: Chuỗi model dự phòng cho Gemini

**Files:**
- Modify: `pipeline/meeting_pipeline/llm/gemini.py`
- Test: `pipeline/tests/unit/test_llm_gemini.py`

**Interfaces:**
- Produces: `GeminiConfig.fallback_models: tuple[str, ...]`, `GeminiConfig.models() -> tuple[str, ...]` (model chính trước, bỏ trùng).

- [ ] Step 1: Viết test, dùng transport giả sẵn có trong file. Transport trả lỗi theo model trong URL.
  - `test_fallback_on_503_uses_next_model`: model 1 trả 503, model 2 trả `response(model="gemini-3.1-flash-lite-001")`. Kết quả `.model == "gemini-3.1-flash-lite-001"`, URL được gọi theo thứ tự.
  - `test_fallback_skips_404_model`
  - `test_401_stops_without_fallback`: raise `PermanentPipelineError`, chỉ 1 model được gọi.
  - `test_all_models_unavailable_is_transient`: `TransientPipelineError` với `ErrorCode.LLM_UNAVAILABLE`.
  - `test_fallback_env_default_empty_and_none`: chưa đặt hoặc `""` thì ra mặc định; `"none"` thì ra `()`; `"a, b,a"` thì ra `("a","b")`.
- [ ] Step 2: `cd pipeline && uv run pytest tests/unit/test_llm_gemini.py -q`. Kỳ vọng các test mới FAIL.
- [ ] Step 3: Cài đặt.
  - Vòng lặp trong `summarize()` qua `config.models()`.
  - 429, 408, 409, ≥500 hoặc lỗi transport thì `log.warning("llm_fallback", extra={...})` (chỉ model và mã) rồi thử model kế.
  - 404 thì thử model kế.
  - Mã khác thì báo permanent như cũ.
  - Hết danh sách thì báo transient với mã cuối.
  - Cập nhật docstring của module (bảng biến).
- [ ] Step 4: Chạy lại cả file. Kỳ vọng PASS, test cũ không đổi.
- [ ] Step 5: Commit `feat(llm): fall back to other Gemini models on overload`.

### Task 2: Cache model trong engine

**Files:**
- Modify: `pipeline/meeting_pipeline/engines/whisper.py`, `pipeline/meeting_pipeline/engines/pyannote.py`
- Test: `pipeline/tests/unit/test_engines.py`, `pipeline/tests/unit/test_engine_pyannote.py`

**Interfaces:**
- Produces:
  - `whisper.load_whisper_model(model: str, device: str, compute_type: str) -> Any`, có `functools.lru_cache(maxsize=1)`.
  - `pyannote._load_pipeline`, cache theo `(model, device)` với `maxsize=1`.
  - Hàm `clear_model_caches()` trong `engines/__init__.py`.
- [ ] Step 1: Viết test.
  - `test_whisper_default_factory_loads_once`: monkeypatch `faster_whisper.WhisperModel` bằng stub đếm số lần gọi; transcribe 2 lần, đếm được 1.
  - `test_pyannote_pipeline_loaded_once`: tương tự, monkeypatch `pyannote.audio.Pipeline.from_pretrained`.
  - Lỗi khi load thì không được cache (`lru_cache` vốn không cache exception; test khẳng định lại điều này).
- [ ] Step 2: Chạy test. Kỳ vọng FAIL.
- [ ] Step 3: Cài đặt. `_load_model` dùng `load_whisper_model` khi `model_factory is None`.
- [ ] Step 4: `uv run pytest tests/unit -q`. Kỳ vọng PASS.
- [ ] Step 5: Commit `perf(engines): keep loaded Whisper/pyannote models in process cache`.

### Task 3: Host thường trú `serve-stages` và runner

**Files:**
- Modify: `pipeline/meeting_pipeline/cli.py` (lệnh `serve-stages`), `pipeline/meeting_pipeline/runner.py`
- Create: `pipeline/meeting_pipeline/stage_host.py`
- Test: `pipeline/tests/unit/test_stage_host.py`; `pipeline/tests/unit/test_runner.py` (fixture autouse, parametrize `PIPELINE_RESIDENT` ∈ {"0","1"} cho test của `run_job`)

**Interfaces:**
- Protocol: stdin nhận mỗi dòng `{"stage": str, "workdir": str, "backend": str|null}`. Stdout in các sự kiện của `run_stage` như hiện có, sau đó `{"event": "exit", "code": int}`.
- Produces:
  - `stage_host.StageHost(python: str, backend: str|None, env: Mapping[str,str])`, có các phương thức:
    - `run(stage, workdir, *, timeout_sec, on_progress, on_tick) -> int`: trả exit code; quá hạn thì raise `StageTimeoutError`.
    - `close() -> None`: kill cả process group.
    - `matches(python, backend, env) -> bool`
  - `stage_host.shared_host(python, backend, env) -> StageHost`, kèm `stage_host.reset_shared_host()`.
  - Runner dùng `_run_stage_resident` khi `resident_enabled(env)`.
- [ ] Step 1: Viết test.
  - `test_host_runs_two_stages_in_one_process`: backend fake, lấy pid qua sự kiện `{"event":"host","pid":N}` mà host in khi khởi động; 2 stage cùng pid.
  - `test_host_timeout_kills_group_and_next_call_restarts`: dùng scenario `timeout`, rồi gọi stage khác, pid mới.
  - `test_host_restarts_when_env_changes`
  - `test_host_dead_is_restarted`: kill pid từ bên ngoài, lần gọi sau vẫn chạy.
  - `test_cancel_kills_resident_host_within_a_second`: tương tự test RT15 hiện có, chạy ở chế độ resident.
  - Toàn bộ test `run_job` hiện có chạy được ở cả 2 chế độ.
- [ ] Step 2: Chạy `uv run pytest tests/unit/test_stage_host.py tests/unit/test_runner.py -q`. Kỳ vọng các test mới FAIL.
- [ ] Step 3: Cài đặt.
  - Host: `Popen(start_new_session=True)`, có thread đọc stdout và stderr như `run_process`.
  - Lỗi transient `OUT_OF_MEMORY`/`STAGE_CRASHED`, exit code lạ, timeout, cancel hoặc callback lỗi thì `close()` và reset shared host.
  - `run_stage()` trong host được gọi y như CLI để giữ hợp đồng file lỗi.
  - Host đóng khi worker thoát (`atexit`).
- [ ] Step 4: Chạy toàn bộ `uv run pytest -q` và `uv run ruff check . && uv run ruff format --check .`. Kỳ vọng PASS.
- [ ] Step 5: Commit `perf(pipeline): resident stage host keeps models loaded between jobs`.

### Task 4: Định dạng dữ liệu và server suy luận

**Files:**
- Modify: `pipeline/pyproject.toml`
  - extra `inference-server = ["fastapi>=0.115,<1", "uvicorn>=0.30,<1"]`
  - dev group thêm `fastapi`
  - cập nhật `uv.lock`
- Modify: `pipeline/meeting_pipeline/cli.py` (lệnh `serve-inference --host 0.0.0.0 --port 8100`); `models.py`/CLI `download-models --only asr`
- Create: `pipeline/meeting_pipeline/inference/__init__.py`, `inference/wire.py`, `inference/server.py`
- Test: `pipeline/tests/unit/test_inference_wire.py`, `pipeline/tests/unit/test_inference_server.py`

**Interfaces:**
- `wire.segments_to_json(list[RawSegment]) -> list[dict]` / `segments_from_json(list[dict]) -> list[RawSegment]`; `turns_to_json` / `turns_from_json` theo `[[start,end,label]]`. Dữ liệu sai thì raise `ValueError`.
- `server.create_app(*, token: str, asr: AsrEngine|None, diarizer: DiarizeEngine|None, max_body: int = 250*1024*1024) -> FastAPI`. Engine `None` thì endpoint tương ứng trả 503 `{"error":"disabled"}`.
- `server.check_token(token: str|None) -> str`: thiếu hoặc ngắn hơn 32 ký tự thì raise `SystemExit` với thông báo tiếng Việt.
- `INFERENCE_STAGES` (mặc định `asr,diarize`) chọn engine nạp khi khởi động. Warm-up chạy trên thread nền; trong lúc đó `/health` trả `loading`.
- [ ] Step 1: Viết test.
  - Wire: round-trip giữ nguyên dữ liệu; JSON thiếu trường thì `ValueError`.
  - Server (TestClient, engine giả):
    - `/health` không cần token.
    - `/v1/asr` không có token hoặc token sai thì 401, body không chứa token.
    - Token đúng thì 200 và segments khớp.
    - Body không phải WAV thì 400.
    - Body lớn hơn `max_body` thì 413.
    - `/v1/diarize?num_speakers=3` truyền đúng 3 vào engine.
    - Engine `None` thì 503.
    - `check_token("short")` thì `SystemExit`.
- [ ] Step 2: Chạy test. Kỳ vọng FAIL.
- [ ] Step 3: Cài đặt.
  - Đọc WAV bằng `engines.base` (ghi file tạm, xóa trong `finally`).
  - So token bằng `hmac.compare_digest`.
  - Dùng `threading.Lock` cho GPU.
  - Log chỉ ghi kích thước và thời gian.
- [ ] Step 4: Chạy `uv run pytest -q`. Kỳ vọng PASS.
- [ ] Step 5: Commit `feat(inference): token-protected ASR/diarization server`.

### Task 5: Engine từ xa và fallback local

**Files:**
- Create: `pipeline/meeting_pipeline/engines/remote.py`
- Modify: `pipeline/meeting_pipeline/engines/__init__.py` (`asr_engine()` và `diarize_engine()` chọn remote khi có `INFERENCE_URL`)
- Test: `pipeline/tests/unit/test_engine_remote.py` (server stub dùng `http.server` chạy trong thread)

**Interfaces:**
- `RemoteConfig(url: str, token: str, timeout_sec: float = 900, fallback_local: bool = True)`, có `from_env() -> RemoteConfig | None`.
- `RemoteAsr(config, local: Callable[[], AsrEngine])`, có `.name` (đổi theo nơi thật sự chạy) và `.transcribe(audio, progress)`.
- `RemoteDiarizer(config, local: Callable[[], DiarizeEngine])`, có `.name` và `.turns(audio, num_speakers)`.
- [ ] Step 1: Viết test.
  - Thành công: `.name == "remote:<model>"`.
  - Các trường hợp fallback sang local, `.name` là tên của engine local:
    - 500
    - 401
    - Kết nối bị từ chối
    - Timeout: dùng `timeout_sec=0.2`, stub chờ 1 s
    - JSON sai schema
    - Server reset kết nối giữa chừng
  - `fallback_local=False` thì lỗi là `TransientPipelineError(MODEL_UNAVAILABLE)`.
  - Có URL mà thiếu token thì `from_env` raise `PermanentPipelineError(MODEL_UNAVAILABLE)`.
  - Log `inference_fallback` không chứa token.
- [ ] Step 2: Chạy test. Kỳ vọng FAIL.
- [ ] Step 3: Cài đặt.
  - Dùng `urllib.request`, gửi `POST` body là file `audio.wav` với `Content-Type: audio/wav` và header `Authorization: Bearer`.
  - `progress(0.5)` khi gửi xong, `progress(1.0)` khi nhận xong.
- [ ] Step 4: Chạy `uv run pytest -q`. Kỳ vọng PASS.
- [ ] Step 5: Commit `feat(engines): remote ASR/diarization with local fallback`.

### Task 6: Nối phía máy nhà

**Files:**
- Modify: `.env.example` (`INFERENCE_URL=`, `INFERENCE_TOKEN=`, `PIPELINE_RESIDENT=1`, `LLM_FALLBACK_MODELS=`, có ghi chú)
- Modify: `scripts/demo_local.sh`: `check` gọi `$INFERENCE_URL/health` khi có URL; in ra `remote ok/loading/không kết nối được (sẽ chạy local)`.
- Modify: `docker-compose.real.yml`, `docker-compose.prod.yml`: truyền `INFERENCE_URL`, `INFERENCE_TOKEN`, `INFERENCE_FALLBACK_LOCAL`, `PIPELINE_RESIDENT`, `LLM_FALLBACK_MODELS` cho worker.
- [ ] Step 1: `bash -n scripts/demo_local.sh`. Chạy `docker compose -f docker-compose.yml -f docker-compose.real.yml config` với env giả. Kỳ vọng hợp lệ và worker có các biến mới.
- [ ] Step 2: Commit `chore(deploy): pass remote inference and fallback settings to the worker`.

### Task 7: Image suy luận

**Files:**
- Create: `infra/docker/inference.Dockerfile`, `infra/docker/inference-entrypoint.sh`
- Modify: `infra/docker/README.md`

**Interfaces:**
- Image chạy uvicorn cổng 8100, user không phải root. Biến môi trường:
  - `INFERENCE_TOKEN` (bắt buộc), `HF_TOKEN`
  - `INFERENCE_STAGES`
  - `TUNNEL` (mặc định 1)
  - `ASR_DEVICE`, `ASR_COMPUTE_TYPE` (mặc định `cuda`/`int8_float16`)
- Whisper `large-v3-turbo` được tải lúc build vào `/models/huggingface/hub` (`download-models --only asr`).
- cloudflared lấy bằng `COPY --from=cloudflare/cloudflared:2026.12.0`.
- [ ] Step 1: Build ở máy: `docker build -f infra/docker/inference.Dockerfile -t local/inference:test .`. Kỳ vọng build xong.
- [ ] Step 2: Chạy `docker run -e INFERENCE_TOKEN=<32+ ký tự> -e INFERENCE_STAGES=asr -e ASR_DEVICE=cpu -e ASR_COMPUTE_TYPE=int8 -e TUNNEL=0 -p 8100:8100`. Kỳ vọng:
  - `/health` chuyển từ `loading` sang `ok`.
  - `curl` `/v1/asr` với WAV 5 s trả 200.
  - Không có token thì 401.
  - Không đặt `INFERENCE_TOKEN` thì container thoát, có thông báo.
- [ ] Step 3: Commit `feat(deploy): inference image with Whisper preloaded and optional tunnel`.

### Task 8: CD và template vast.ai

**Files:**
- Modify: `.github/workflows/cd.yml`: job `inference-image`.
  - PR (khi đổi `infra/docker/inference*`, `pipeline/**`): build kèm smoke trên CPU như Task 7, chỉ ASR.
  - main/tag: push lên `ghcr.io/<owner>/se2026_codex-inference` và `docker.io/${{ vars.DOCKERHUB_USERNAME }}/meeting-inference` (bước Docker Hub chỉ chạy khi `vars.DOCKERHUB_USERNAME != ''`).
  - Tag giống các image khác.
  - Có bước dọn đĩa runner.
- Create: `scripts/vast_template.sh`: bọc `vastai create template`, bắt buộc có `VAST_API_KEY` và `INFERENCE_IMAGE`; không đưa secret vào template.
- Create: `docs/deploy/vast.md`:
  - Tạo token.
  - Đặt biến môi trường ở tài khoản vast.
  - Tạo template qua web và CLI.
  - Thuê instance, lấy URL tunnel từ log, đặt vào `.env`.
  - Dừng instance.
  - Chi phí và quyền riêng tư (host cộng đồng so với secure cloud).
  - Cách kiểm tra.
- Modify: `docs/deploy/README.md` (bảng workflow, sơ đồ), `README.md` (dòng tóm tắt).
- [ ] Step 1: Kiểm cú pháp workflow bằng parse YAML. Chạy `bash -n scripts/vast_template.sh`. Đối chiếu flag của `vastai create template` với tài liệu chính thức.
- [ ] Step 2: Commit `ci(cd): build and publish the inference image; vast.ai template script and guide`.

### Task 9: Kiểm chứng thật và PR

- [ ] Đo VRAM khi giữ cả Whisper lẫn pyannote trên GTX 1650 Ti (`nvidia-smi` trong lúc job chạy). Nếu OOM thì ghi lại và đặt mặc định cho máy này trong `.env.example`/tài liệu.
- [ ] `demo_local.sh start` ở chế độ resident, xử lý lại 4 cuộc họp YouTube, so thời gian từng stage với report 061.
- [ ] Chạy `serve-inference` native trên GPU ở cổng 8100, đặt `INFERENCE_URL=http://127.0.0.1:8100`.
  - Xử lý 1 cuộc họp, model trong transcript là `remote:`.
  - Tắt server giữa job, job vẫn xong bằng local.
- [ ] Chạy toàn bộ test của pipeline, backend và frontend như CI. Ghi số liệu vào `docs/evidence/` (không có đường dẫn tuyệt đối), viết report, mở PR, chờ CI xanh, tự review rồi merge (merge commit).
