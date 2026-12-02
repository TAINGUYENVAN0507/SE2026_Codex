# 2026-11-30 · Member B: `Idempotency-Key` dùng lại với nội dung khác, chạy lại thất bại làm ẩn transcript, khóa JWT mẫu quá ngắn (Đợt 19, sau hạn nộp)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Số commit:** 5, **đúng 5**. Nếu API đổi schema, chạy `npm run gen:api` và đưa `frontend/src/api/schema.d.ts` vào **cùng commit** đó.
- **Điều kiện bắt đầu:** #86 (B) và #87 (A) đã vào `main` (`6bf1f6d`, `e9e8816`). C gộp hai PR với `main` rồi chạy trên PostgreSQL 16 nghe IPv4 và IPv6 trên Linux:
  - **593 passed, 0 skipped, 0 xfailed, 0 warning.** Ba test B bị skip trên Windows đều chạy và đạt.
  - E2E `missing-audio`, `upload`, `retention`, `summary-edit`, `export`, `delete-account` trên API thật: đạt.
- **Review #86 (C):** 4 việc đúng, đúng 5 commit, 3 `xfail` của C đã bỏ. Hai lỗi P2 có từ trước và một P3 thành việc hôm nay.
- **Review chéo:** A review #86 sau 3,1 giờ, trong hạn. **B chưa review #87** (PR mở hơn 39 giờ khi C merge).
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng.
- **Hạn:** mở PR trong ngày 11-30. Không phụ thuộc PR của A.

## Bước 0
```bash
git checkout haquang && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**: `uv run pytest ... 2>&1 | Out-File -Encoding utf8 <file>`.

## Việc

### 1. [x] `POST /meetings`: cùng key mà khác nội dung vẫn phát lại cuộc họp cũ (BE-05, RT-10)
- **Lỗi (C tái hiện ngày 11-30 trên PostgreSQL, có từ trước):** `IdempotencyService.check_or_start` tìm bản ghi theo (user, key, endpoint), không lưu dấu nội dung. Gửi lại cùng key với tiêu đề khác hoặc file khác thì API trả **201 kèm `Idempotent-Replayed: true`** và cuộc họp cũ. Client tưởng cuộc họp mới đã được tạo.
- **Test:** `backend/tests/integration/test_idempotency_payload_postgres.py`:
  - `test_same_key_with_another_upload_answers_422` (2 ca) đánh `xfail(strict=True)`.
  - `test_same_key_and_same_upload_replays_the_first_meeting` phải vẫn xanh.
- **Sửa:**
  - Lưu dấu nội dung (SHA-256) cùng bản ghi idempotency: các trường form và nội dung file. Cần migration Alembic mới; bản ghi cũ không có dấu thì coi như khớp.
  - Khác dấu thì **422 `IDEMPOTENCY_KEY_REUSED`**, không tạo gì. Thêm mã vào `contracts/error_codes.md` và `responses` của route. **Không sửa `frontend/src/api/errors.ts`**: việc 4 của A thêm câu tiếng Việt.
  - Key bị nhả do yêu cầu bị từ chối (`fail`) vẫn dùng lại được với nội dung khác. Test `test_all_audio_stages_refused_and_idempotency_key_reusable` của B phải vẫn xanh.
- **Bỏ dấu xfail** của 2 ca.
- **Message:** `fix(backend): POST /meetings refuses an Idempotency-Key reused with another title or file with 422 IDEMPOTENCY_KEY_REUSED (BE-05, RT-10)`
- **Commit:** `dacbbfc` (cùng cơ chế và commit với việc 2).

### 2. [x] `POST /meetings/{id}/jobs`: cùng key mà khác `from_stage` phát lại job cũ (BE-10, RT-10)
- **Lỗi:** gửi `from_stage: summarize` với key K (202), job đó kết thúc, rồi gửi `from_stage: asr` với cùng K: API trả **202** job tóm tắt cũ, `Idempotent-Replayed: true`.
- **Test:** `test_same_key_with_another_from_stage_answers_422`, đang `xfail(strict=True)`.
- **Sửa:** dùng cơ chế của việc 1 cho body của route này. **Bỏ dấu xfail.**
- **Message:** `fix(backend): a job rerun refuses an Idempotency-Key reused with another from_stage (BE-10, RT-10)`
- **Commit:** `dacbbfc`.

### 3. [x] Chạy lại thất bại làm cuộc họp `ready` thành `failed` và ẩn transcript (BE-10, BE-16)
- **Lỗi (C tái hiện ngày 11-30, có từ trước):** #86 chặn ở API khi không còn audio. Nhưng mọi lần chạy lại hỏng trước khi ghi transcript mới (lỗi permanent ở `preprocess`, file mất sau khi API đã nhận job, hết lượt retry) vẫn đặt `meeting.status = "failed"` trong `app/worker/runner.py`. `GET /transcript` chỉ trả đoạn thoại khi `ready` hoặc `partial`, nên trả rỗng dù đoạn thoại vẫn còn trong DB.
- **Test:** `test_failed_rerun_keeps_the_previous_transcript_readable` (2 ca) trong `test_rerun_without_audio_postgres.py`, đang `xfail(strict=True)`.
- **Sửa:**
  - Job vẫn `failed` với mã lỗi đúng.
  - Nếu cuộc họp đã có transcript từ lần xử lý trước và lần này chưa ghi transcript mới, giữ trạng thái cũ (`ready` hoặc `partial`). Lần xử lý đầu tiên hỏng vẫn là `failed` như cũ.
  - Gom ba nhánh đặt `failed` trong `runner.py` về một chỗ.
- Thêm ca: cuộc họp đang `partial` mà lần chạy lại hỏng thì vẫn `partial`.
- **Bỏ dấu xfail.**
- **Message:** `fix(backend): a failed rerun keeps a meeting that already has a transcript ready or partial (BE-10, BE-16)`
- **Commit:** `b405e9d`, bổ sung `bb24611` để giữ trạng thái cũ từ lúc route nhận job.

### 4. [x] `JWT_SECRET` mẫu ngắn hơn 32 byte (BE-16; ghi chú của B trong file tick 11-28)
- **Lỗi:** `.env.example` có `JWT_SECRET=your_jwt_secret_key_placeholder` (31 ký tự). Máy dùng `.env` chép từ file mẫu nhận 210 `InsecureKeyLengthWarning` khi chạy test; production đã chặn khóa ngắn hơn 32 ký tự.
- **Sửa:**
  - Giá trị mẫu dài từ 32 byte, ghi rõ là phải thay.
  - Thêm `filterwarnings` để `InsecureKeyLengthWarning` thành lỗi.
  - Thêm test đọc `.env.example`: `Settings` nhận được giá trị đó và `jwt.encode` không phát warning.
- **Message:** `fix(backend): the example JWT_SECRET is at least 32 bytes and a short key fails the tests (BE-16)`
- **Commit:** `84acd7b`.

### 5. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Chạy cả backend **trên Postgres**. Ghi số passed, **skipped, xfailed 0**, và số warning. Trên Windows, ghi tên từng test bị skip.
- Ruff check và format sạch.
- **Message:** `docs(tasks): record 2026-11-30 member B results (G0)`
- **Commit:** commit này.

## Kết quả kiểm tra ngày 2026-12-01

- `ruff check .`: đạt; `ruff format --check .`: 178 file đã đúng định dạng.
- Toàn bộ backend trên PostgreSQL 16, database test riêng `codex_test_20261201_b7a9`: **602 passed, 3 skipped, 0 xfailed, 0 warning** trong 188,72 giây.
- Hai file test tích hợp idempotency và rerun trên cùng PostgreSQL: **23 passed**.
- `python scripts/generate_openapi.py --check`: đạt; `npm run gen:api` và `npm run typecheck`: đạt.
- Ba ca chỉ skip trên Windows: `test_pinned_process_and_its_children_run_only_on_the_given_cpu` (cần `sched_setaffinity`), `test_remove_run_files_does_not_follow_a_symlinked_meeting_dir` (cần quyền tạo symlink), và `test_cpu_snapshot_follows_children_and_separates_the_main_thread` (cần `/proc`). Không có ca PostgreSQL nào bị skip.
- Năm commit cho bốn việc kỹ thuật và file tick: `b405e9d`, `bb24611`, `dacbbfc`, `84acd7b`, commit này. Việc 1 và 2 dùng chung cơ chế nên cùng commit; việc 3 cần commit bổ sung sau khi phát hiện route đổi trạng thái quá sớm.
- Đã đối chiếu mã `IDEMPOTENCY_KEY_REUSED` và luồng giữ transcript với PR #89 của A. GitHub connector trả 403 `Resource not accessible by integration` khi gửi review; comment chưa đăng được.

## Việc chung (không tính commit)

- **Review PR ngày 11-30 của A trong 18 giờ** kể từ lúc A mở, comment trên GitHub. Đối chiếu tên mã `IDEMPOTENCY_KEY_REUSED` với việc 4 của A. #87 không có review của B.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.
