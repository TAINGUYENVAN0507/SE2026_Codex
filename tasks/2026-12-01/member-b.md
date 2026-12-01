# 2026-12-01 · Member B: sửa hai điểm chặn của #90 (tóm tắt báo `failed` khi đang tạo lại, khóa JWT mẫu lọt production), chặn sửa trong lúc chạy lại, Compose mặc định 4 process (Đợt 20, sau hạn nộp)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`, **push thêm vào #90** (không mở PR mới).
- **Số commit:** 5, **đúng 5**. Nếu API đổi schema, chạy `npm run gen:api` và đưa `frontend/src/api/schema.d.ts` vào **cùng commit** đó.
- **Điều kiện bắt đầu:**
  - #89 (A) đã vào `main` (`176d1c0`). PR ngày 12-01 của C đã vào `main` (C ghi hash trong `member-c.md`).
  - **#90 chưa merge: C yêu cầu sửa** (review 12-01, 3,0 giờ sau khi mở). Phần dấu nội dung cho `Idempotency-Key` và gom nhánh `failed` trong `runner.py` đúng hướng; 3 ca `xfail` idempotency của C đã xanh. Hai điểm chặn là việc 1 và việc 2 dưới đây.
  - CI #90 đỏ ở `frontend/test` vì `errorCoverage.test.ts` cần bản dịch `IDEMPOTENCY_KEY_REUSED` nằm trong #89. Bước 0 lấy `main` là hết.
- **Review chéo:** B không review #89 (A). Ghi chú của B trong file tick 11-30: GitHub connector trả 403 khi gửi review; dùng giao diện web hoặc `gh pr review` bằng tài khoản của B.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng.
- **Hạn:** push trong ngày 12-01.

## Bước 0
```bash
git checkout haquang && git fetch origin && git merge origin/main
```
Sau bước này, hai test bảo vệ của C chạy trong nhánh của B và **đỏ** cho tới khi xong việc 1 và việc 2. Đó là chủ đích.

Log ghi **UTF-8**: `uv run pytest ... 2>&1 | Out-File -Encoding utf8 <file>`.

## Việc

### 1. [x] Tạo lại tóm tắt trên cuộc họp `partial` phải báo `pending` tới khi job xong (BE-10, FE-12)
- **Lỗi (#90, commit `bb24611`):** route không còn đặt `processing` cho cuộc họp `ready`/`partial`. `GET /summary` khi chưa có dòng summary trả `failed` nếu cuộc họp `failed`/`partial`. C đo trên PostgreSQL ngày 12-01, ngay sau `POST /jobs {"from_stage": "summarize"}` (202), trước khi worker chạy:

  | Cây | `GET /meetings/{id}` | `GET /summary` |
  |---|---|---|
  | `main` | `processing` | `pending` |
  | `main` + #89 + #90 | `partial` | `failed` |

  Giao diện chỉ poll tóm tắt khi `pending`, nên nút "Tạo lại tóm tắt" hiện lại ngay, bấm nữa gặp 409 `JOB_ALREADY_ACTIVE`, và tóm tắt mới không tự hiện.
- **Test:** `test_summary_retry_on_a_partial_meeting_stays_pending_until_the_job_ends` trong `backend/tests/integration/test_rerun_in_progress_postgres.py`. Xanh trên `main`, đỏ trên #90 (`('failed', 'ready')`).
- **Sửa:** B chọn hướng, ghi lý do trong commit body. Ví dụ:
  - (a) route vẫn đặt `processing`; worker gặp lỗi trước khi ghi transcript mới thì khôi phục theo dữ liệu: còn đoạn thoại và có dòng summary → `ready`, còn đoạn thoại mà không có summary → `partial`; hoặc
  - (b) giữ `bb24611`, nhưng `GET /summary` (và trạng thái cuộc họp nếu cần) trả `pending` khi cuộc họp có job `queued`/`running`/`retry_scheduled`.
- **Phải còn xanh:** `test_failed_rerun_keeps_the_previous_transcript_readable` (4 ca của B), `test_summary_rerun_still_works_after_the_audio_expired`, `test_rerun_that_needs_audio_is_refused_and_the_transcript_stays`.
- **Message:** `fix(backend): a summary retry on a partial meeting reports pending until its job ends (BE-10, FE-12)`
- **Commit:** `1e16566`.

### 2. [x] Production phải từ chối `JWT_SECRET` trong `.env.example` (BE-16, PRIV)
- **Lỗi (#90, commit `84acd7b`):** `Settings(ENVIRONMENT="production", JWT_SECRET=<giá trị mẫu>)` với giá trị cũ (31 ký tự) bị từ chối, với giá trị mới (68 ký tự) **được nhận**. README hướng dẫn `cp .env.example .env`, nên ai đặt `ENVIRONMENT=production` sẽ ký token bằng khóa công khai trong repo. Đề bài 11-30 của C chỉ ghi "≥ 32 byte"; thiếu sót của đề bài thuộc về C.
- **Test:** `backend/tests/unit/test_example_env_secrets.py` (2 ca). Xanh trên `main`, đỏ trên #90 (`DID NOT RAISE`).
- **Sửa:**
  - Hằng số giá trị mẫu trong `app/core/config.py`; validator production từ chối nó với cùng câu "JWT_SECRET không an toàn cho môi trường production".
  - Test của B so hằng số với dòng `JWT_SECRET=` trong `.env.example` để hai nơi không lệch nhau.
  - README (mục chạy local) ghi lệnh sinh khóa: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- **Message:** `fix(backend): production refuses the example JWT_SECRET from .env.example (BE-16)`
- **Commit:** `c5c0953`.

### 3. [x] Sửa transcript trong lúc job chạy lại sẽ ghi transcript mới: trả 409 thay vì để mất (BE-10, BE-16)
- **Lỗi (C tái hiện ngày 12-01 trên PostgreSQL, có từ trước trên `main`):** cuộc họp `ready` nhận `POST /jobs {"from_stage": "asr"}` (202). Trong lúc job chờ, `PATCH /segments/{id}` và `PATCH /speakers/{id}` vẫn trả **200**. Worker chạy xong thì thay toàn bộ đoạn thoại và người nói, bản sửa mất, không báo gì. Trên `main` transcript bị ẩn trong lúc chạy lại nên chủ yếu lộ qua API; với #90 transcript hiện trong lúc chạy lại nên người dùng sửa được.
- **Test:** `test_an_edit_while_a_transcript_rerun_is_queued_is_refused` (2 ca: nội dung đoạn, tên người nói), đang `xfail(strict=True)`.
- **Sửa:**
  - Hai route trả **409 `JOB_ALREADY_ACTIVE`** khi cuộc họp có job `queued`/`running`/`retry_scheduled` mà `from_stage` khác `summarize` (job đó sẽ ghi transcript mới). Job chỉ tạo lại tóm tắt **không** chặn sửa transcript.
  - Không đổi `version`, không ghi `EditEvent` khi từ chối.
  - Thêm 409 vào `responses` của hai route; `gen:api` nếu OpenAPI đổi.
  - **Bỏ dấu xfail.**
- **Message:** `fix(backend): transcript and speaker edits are refused with 409 while a rerun that rewrites the transcript is queued or running (BE-10, BE-16)`
- **Commit:** `125c50a`.

### 4. [x] Cấu hình mặc định của Compose phải là cấu hình đạt mốc 247 client (AD-018)
- **Vấn đề:** `docker-compose.yml` đặt `API_WORKERS: 1`. Từ 11-11, 1 process chưa đạt mốc 2,0 s ngày nào (hôm nay 0/4, 2,51 đến 2,58 s; `docs/evidence/load-247/default-2026-12-01/README.md`). ROADMAP ghi việc đổi mặc định là quyết định cấu hình còn treo từ 11-16.
- **Số đo C đã có:**
  - 4 process với `API_MAX_INFLIGHT=20`: đạt 11-10 (10/12), 11-15 (9/9), 11-16, 11-17, 11-19, 11-24, 11-27 (2/2, lúc máy đo bận), 11-28 (4/4, 1,18 đến 1,43 s). Không đạt 11-11 (0/15).
  - 2 process với `API_MAX_INFLIGHT=40`: dao động theo tải máy (11-27 0/8, 11-28 4/4, 11-30 0/4, 12-01 3/4).
- **Quyết định của nhóm trưởng (C):** mặc định 4 process.
- **Sửa:**
  - Service `api` trong `docker-compose.yml`: `API_WORKERS: 4`, `API_MAX_INFLIGHT: 20` (4 × 20 + 20 = 100 = `max_connections` của Postgres).
  - Test đọc `environment` của service `api` trong `docker-compose.yml`, tạo `Settings` từ đó: validator đạt, `API_WORKERS × API_MAX_INFLIGHT + DB_RESERVED_CONNECTIONS ≤ POSTGRES_MAX_CONNECTIONS`. Ai đổi `API_WORKERS` mà không đổi `API_MAX_INFLIGHT` thì test đỏ. Có thể đặt cạnh `test_docker_compose_logging.py`.
  - README ghi cấu hình mặc định và link bằng chứng 11-28.
- **Kiểm tra:** CI `compose-smoke` xanh. Nếu máy B có Docker, `docker compose up` rồi gọi `/health` một lần và ghi lại; không có Docker thì ghi rõ "chỉ CI".
- **Message:** `fix(infra): compose runs 4 API processes with API_MAX_INFLIGHT 20, the configuration that meets 247 clients (AD-018)`
- **Commit:** `b8b22fa`.

### 5. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Chạy cả backend **trên Postgres**. Ghi số passed, **skipped, xfailed 0**, và số warning. Trên Windows, ghi tên từng test bị skip.
- Ruff check và format sạch; `python scripts/generate_openapi.py --check` đạt.
- **Message:** `docs(tasks): record 2026-12-01 member B results (G0)`
- **Commit:** commit này.

## Kết quả kiểm tra ngày 2026-12-01

- Toàn bộ backend trên PostgreSQL 16 trong database test riêng `codex_test_20261201_b7a9`: **609 passed, 3 skipped, 0 xfailed, 0 warning** trong 208,50 giây.
- Ba ca skip chỉ do Windows: `test_pinned_process_and_its_children_run_only_on_the_given_cpu` (`sched_setaffinity`), `test_remove_run_files_does_not_follow_a_symlinked_meeting_dir` (quyền tạo symlink), `test_cpu_snapshot_follows_children_and_separates_the_main_thread` (`/proc`). Không skip test PostgreSQL.
- `ruff check .`: đạt; `ruff format --check .`: 181 file đã đúng định dạng; `python scripts/generate_openapi.py --check`: đạt.
- `npm run gen:api`, `npm run typecheck`, `npm run test:coverage`: đạt; frontend **386 passed**.
- Smoke Compose: `docker compose up -d api`, `/health` trả **200**, container `healthy`, `docker compose top api` có bốn worker Uvicorn. Đã dừng API sau smoke; PostgreSQL được giữ nguyên.
- CI #90 trước khi đồng bộ `main`: chỉ `frontend/test` đỏ vì bản dịch `IDEMPOTENCY_KEY_REUSED` của A chưa vào `main`; #89 đã merge và frontend coverage local xanh. Đang chờ CI chạy lại sau khi push.
- GitHub connector trả 403 khi gửi review/comment hoặc sửa nội dung PR; chưa đăng được phản hồi review của C trên #90.

## Việc chung (không tính commit)

- **Review PR ngày 12-01 của A trong 18 giờ** kể từ lúc A mở, comment trên GitHub. Đối chiếu việc 1 và việc 3 của A với việc 1 và việc 3 của B.
- Trả lời từng điểm review của C trên #90, ghi commit sửa.
