# Thiết kế: Gemini dự phòng, model thường trú, suy luận từ xa trên vast.ai

Ngày 2026-12-17. Người duyệt: nhóm trưởng (member C).

## Mục đích

- Tóm tắt không bị mất khi Gemini quá tải: ngày 2026-12-17, cuộc họp 01 gặp 3 lần `503 UNAVAILABLE` liên tiếp, mất khoảng 3 phút rồi thất bại.
- Bớt thời gian nạp lại model ở mỗi job: Whisper mất khoảng 18 s, pyannote mất 20–34 s, lặp lại ở mỗi cuộc họp.
- Muốn GPU mạnh hơn thì thuê vast.ai, nhưng **máy nhà vẫn giữ db, api, web, worker và toàn bộ dữ liệu**. Instance vast chỉ chạy model. Trả instance thì không mất gì.

## Mục tiêu, không làm, không được xảy ra

- Mục tiêu:
  - Gemini lỗi tạm thời thì thử model kế tiếp.
  - Model nằm sẵn trong RAM/VRAM giữa các job.
  - Có image server suy luận trên Docker Hub (và GHCR), cùng template vast.ai.
  - Worker gọi server qua HTTPS kèm token.
  - Remote lỗi thì tự chạy model ở máy nhà.
- Không làm:
  - Không chạy 24/7.
  - Không chuyển db/api/web lên vast.
  - Không fallback cho Anthropic.
  - Không tự động thuê hay trả instance.
- Không được xảy ra:
  - Mở Postgres ra Internet.
  - Server suy luận lưu hoặc log nội dung audio/transcript.
  - Job thất bại chỉ vì instance vast tắt.
  - Secret nằm trong image, template hoặc repo.
  - Đóng pyannote (model gated) vào image công khai.

## Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| A. Cả hệ thống trong 1 container trên vast | Có link khi máy nhà tắt; mất dữ liệu khi trả instance; image khoảng 10 GB | Không chọn |
| B. Máy nhà giữ hệ thống, vast chạy server suy luận | Giữ dữ liệu; máy nhà phải bật; audio gửi sang host thuê | **Chọn** |
| B'. Chạy nguyên worker trên vast | Worker cần Postgres và ổ đĩa chung với API, phải mở db ra ngoài | Loại |

Với model thường trú, có hai cách: chạy stage ngay trong process worker, hoặc dùng **tiến trình con sống lâu**. Chọn cách sau, vì vẫn kill được khi quá timeout hoặc bị hủy, đúng như runner hiện tại đảm bảo.

## Thiết kế

### 1. Gemini dự phòng (`pipeline/meeting_pipeline/llm/gemini.py`)

- `LLM_FALLBACK_MODELS`: danh sách model, phân cách bằng dấu phẩy.
  - Không đặt hoặc để rỗng thì dùng mặc định `gemini-3.1-flash-lite,gemini-2.5-flash`.
  - `none` thì tắt dự phòng.
- Thứ tự thử: `LLM_MODEL` trước, rồi đến các model dự phòng (bỏ model trùng).
- 429, 408, 409, 5xx hoặc lỗi mạng (sau khi SDK đã retry) thì log `llm_fallback` (model cũ, model mới, mã HTTP) rồi thử model kế.
- 404 ở một model (model không tồn tại) thì bỏ qua model đó.
- 400, 401, 403, 422 thì báo permanent ngay. Key dùng chung cho mọi model, nên đổi model cũng vô ích.
- Hết danh sách mà vẫn lỗi thì báo transient `LLM_UNAVAILABLE` như hiện nay; retry ở cấp job giữ nguyên.
- Summary ghi model đã thực sự trả lời (`model_version`), như hiện nay.

### 2. Model thường trú trên máy nhà (`runner.py`, `cli.py`, engines)

- Lệnh mới `python -m meeting_pipeline serve-stages`:
  - Đọc từng dòng JSON từ stdin, dạng `{"stage","workdir","backend"}`.
  - Chạy đúng logic của `run_stage()` hiện có, in sự kiện ra stdout như cũ.
  - Mỗi request kết thúc bằng `{"event":"exit","code":N}`.
- Engine giữ model đã nạp trong cache cấp module, khóa theo config. Với subprocess một lần như hiện nay thì cache này vô hại.
- Runner:
  - Khi `PIPELINE_RESIDENT=1` (mặc định), dùng một host dùng chung cho mỗi process worker.
  - Host đã chết, hoặc env/backend/python khác với lần trước, thì khởi động lại host.
  - Quá timeout, bị hủy, callback lỗi, mã thoát lạ, hoặc lỗi `OUT_OF_MEMORY`/`STAGE_CRASHED` thì kill cả process group của host rồi bỏ host. Lần sau sẽ khởi động host mới, giải phóng VRAM.
- `PIPELINE_RESIDENT=0` giữ nguyên cách cũ, mỗi stage một subprocess.
- Cần đo VRAM trên GTX 1650 Ti 4 GB khi Whisper và pyannote cùng nằm trong bộ nhớ. Nếu không vừa thì ghi lại và để mặc định bằng 0 cho máy đó.

### 3. Server suy luận và engine từ xa

Server: lệnh `python -m meeting_pipeline serve-inference`, dùng extra mới `inference-server` (FastAPI + uvicorn).

| Endpoint | Auth | Mô tả |
|---|---|---|
| `GET /health` | không | `{"status":"ok"\|"loading","asr":model,"diarize":model,"device"}`, không có dữ liệu người dùng |
| `POST /v1/asr` | Bearer | Body là WAV 16 kHz mono (`audio/wav`), trả `{"model","segments":[RawSegment…]}` |
| `POST /v1/diarize?num_speakers=N` | Bearer | Body là WAV, trả `{"model","turns":[[start,end,label]…]}` |

- Token lấy từ `INFERENCE_TOKEN`: thiếu hoặc ngắn hơn 32 ký tự thì không khởi động. So sánh bằng hằng thời gian (constant-time).
- Một lock cho GPU, xử lý tuần tự từng request.
- Giới hạn body 250 MB.
- Audio chỉ nằm trong RAM hoặc file tạm và bị xóa sau request.
- Log chỉ ghi kích thước và thời gian.
- Khi khởi động, nạp sẵn cả hai model (warm-up). Trong lúc nạp, `/health` trả `loading`.

Client: `RemoteAsr` và `RemoteDiarizer` (stdlib `urllib`), chọn qua `asr_engine()` và `diarize_engine()` khi có `INFERENCE_URL`.

| Biến | Mặc định |
|---|---|
| `INFERENCE_URL` | rỗng, tức chạy local |
| `INFERENCE_TOKEN` | bắt buộc khi có URL |
| `INFERENCE_TIMEOUT_SEC` | 900 |
| `INFERENCE_FALLBACK_LOCAL` | 1 |

- Remote lỗi (kết nối, timeout, 5xx, 401/403, response sai schema) thì log `inference_fallback` với lý do (không kèm nội dung) và chạy engine local.
- Tên model trong artifact có tiền tố `remote:`, nhờ đó transcript cho biết đã chạy ở đâu.
- Khi `INFERENCE_FALLBACK_LOCAL=0`, remote lỗi thì báo transient `MODEL_UNAVAILABLE`.

Image `infra/docker/inference.Dockerfile`:

- Gồm python slim, venv pipeline (cuda, `asr`, `diarize-gpu`, `inference-server`), cloudflared, và Whisper `large-v3-turbo` tải sẵn lúc build.
- pyannote tải lúc khởi động bằng `HF_TOKEN`.
- Entrypoint:
  - Kiểm tra token.
  - Chạy uvicorn ở cổng 8000.
  - `TUNNEL=1` (mặc định) thì mở Cloudflare quick tunnel, in URL HTTPS ra log và ghi vào `/tmp/public_url`.

Phát hành và vast:

- `cd.yml` build image này:
  - Push lên GHCR, có dùng `GITHUB_TOKEN`.
  - Push lên Docker Hub nếu có `DOCKERHUB_USERNAME` (biến) và `DOCKERHUB_TOKEN` (secret); thiếu thì bỏ qua và có thông báo.
- Có smoke test của image trên CPU trong CI: `/health` báo `ok` và gọi ASR trên audio 5 s.
- `scripts/vast_template.sh` tạo template bằng CLI `vastai`, chỉ khi người dùng đặt `VAST_API_KEY`.
- Tài liệu có các bước làm trên web UI.
- `INFERENCE_TOKEN`, `HF_TOKEN` đặt ở biến môi trường cấp tài khoản vast, không nằm trong template.

Phía máy nhà:

- `.env.example` thêm các biến `INFERENCE_*`.
- `demo_local.sh` và compose truyền các biến này cho worker.
- `demo_local.sh check` gọi `/health` của server.

## Kiểm chứng

- Unit test:
  - Chuỗi model dự phòng Gemini.
  - Host thường trú: chạy nhiều request, kill khi timeout hoặc hủy, khởi động lại.
  - Auth và giới hạn của server.
  - Client từ xa: thành công, các kiểu lỗi, fallback.
- Chạy thật trên máy:
  - Bật server suy luận native trên GPU, trỏ `INFERENCE_URL` vào đó, xử lý 4 cuộc họp YouTube và so thời gian với số liệu của report 061.
  - Tắt server giữa chừng để thấy job vẫn xong nhờ fallback local.
- Build image inference ở máy, chạy trên CPU, `/health` báo `ok`, gọi được ASR.
- Chưa kiểm được và sẽ ghi rõ: push lên Docker Hub (chờ secret), chạy thật trên vast (chờ tài khoản của người dùng).

## Để lại cho người làm

Tên module, cách chia file test, chi tiết TimeoutPolicy cho host, và nội dung tài liệu vast.
