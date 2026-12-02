# 2026-12-02 · Member B: dấu nội dung gồm tên file, tóm tắt `pending` khi chạy lại toàn bộ, khóa thứ tự giữa sửa và chạy lại, race của `Idempotency-Key`, trạng thái job trong danh sách, ADR trạng thái khi chạy lại (Đợt 21, sau hạn nộp)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Số commit:** 10, **đúng 10**. Nếu API đổi schema, chạy `npm run gen:api` và đưa `frontend/src/api/schema.d.ts` vào **cùng commit** đó.
- **Điều kiện bắt đầu:** #90 (B) và #92 (A) đã vào `main` (`6d6ae10`, `abe90c8`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Backend trên PostgreSQL 16: **612 passed, 0 skipped, 0 xfailed, 0 warning**. Ruff sạch, OpenAPI không drift.
  - Frontend 392 passed; E2E trên API thật 13 test ở 6 kịch bản (có `summary_fail_once`) đều đạt.
  - `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Review #90 (C, 12-02):** hai điểm chặn đã sửa, việc 3 và 4 đúng đề bài. Ba ghi chú thành việc 1, 2, 3 hôm nay.
- **Review chéo:** B không review #92 (A).
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng ngoài việc 6.
- **Hạn:** mở PR trong ngày 12-02. Không phụ thuộc PR của A. Việc 6 đổi contract; A dùng trường mới ở đợt sau, sau khi PR của B vào `main`.

## Bước 0
```bash
git checkout haquang && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**: `uv run pytest ... 2>&1 | Out-File -Encoding utf8 <file>`.

## Việc

### 1. [x] Dấu nội dung của upload phải gồm tên file khi tên file làm tiêu đề (RT-10, BE-05)
- **Lỗi (C tái hiện ngày 12-02 trên PostgreSQL, sau #90):** cùng `Idempotency-Key`, cùng byte, không nhập tiêu đề, tên file khác: API trả **201 kèm `Idempotent-Replayed: true`** và cuộc họp mang tên file cũ. Tiêu đề mặc định lấy từ `file.filename` (`upload.py`) nhưng dấu không gồm tên file.
- **Test:** `test_same_key_with_another_filename_and_no_title_answers_422` trong `test_idempotency_payload_postgres.py`, đang `xfail(strict=True)`.
- **Sửa:** đưa tiêu đề **sau khi** áp tiêu đề mặc định vào dấu (hoặc thêm tên file). Ca thử lại đúng nội dung vẫn phát lại. **Bỏ dấu xfail.**
- **Message:** `fix(backend): an upload without a title fingerprints the filename used as its title (RT-10, BE-05)`

### 2. [x] Chạy lại toàn bộ cuộc họp `partial`: tóm tắt báo `pending` trong lúc job chạy (BE-10, FE-12)
- **Lỗi (C, 12-02):** `GET /summary` chỉ tính job có `from_stage == "summarize"`. Job từ `null`/`asr` cũng kết thúc bằng bước tóm tắt, nhưng trong lúc chờ API trả `failed` và giao diện hiện nút "Tạo lại tóm tắt"; bấm thì 409.
- **Test:** `test_a_full_rerun_of_a_partial_meeting_keeps_the_summary_pending` (2 ca) trong `test_rerun_in_progress_postgres.py`, đang `xfail(strict=True)`.
- **Sửa:** mọi job đang hoạt động của cuộc họp đều sẽ chạy bước tóm tắt, nên cứ có job `queued`/`running`/`retry_scheduled` là `pending`. **Bỏ dấu xfail.** Các test bảo vệ của C ngày 12-01 phải còn xanh.
- **Message:** `fix(backend): the summary stays pending while any rerun of the meeting is active (BE-10, FE-12)`

### 3. [x] Sửa transcript và nhận job chạy lại không được chen nhau (BE-10, BE-16)
- **Vấn đề (C đọc code khi review #90, chưa tái hiện):** `ensure_transcript_edit_is_safe` đọc job đang hoạt động rồi mới ghi bản sửa; `POST /jobs` kiểm `HAS_USER_EDITS` rồi mới tạo job. Hai request chạy song song có thể cùng vượt qua kiểm tra: bản sửa được commit, job vẫn được nhận và về sau ghi đè.
- **Làm:**
  - **Test đỏ trước** trên PostgreSQL với hai kết nối riêng (không dùng chung `db_session`): request A giữ transaction sau bước kiểm, request B chạy đầy đủ; ghi log đỏ.
  - Sửa bằng khóa hàng cuộc họp (`SELECT ... FOR UPDATE`) ở cả hai đường, hoặc cách tương đương; giải thích trong commit body.
  - Cập nhật mô tả `JOB_ALREADY_ACTIVE` trong `contracts/error_codes.md`: mã này nay cũng dùng cho sửa transcript và người nói.
- **Message:** `fix(backend): a transcript edit and a rerun request on the same meeting are serialized by a row lock (BE-10, BE-16)`

### 4. [x] Race của `Idempotency-Key`: khác nội dung thì luôn 422 (RT-10, BE-05)
- **Vấn đề (review #90):** nhánh tuần tự trả 422 `IDEMPOTENCY_KEY_REUSED` khi bản ghi đang `processing` có dấu khác; nhánh `IntegrityError` (hai request cùng chèn) trả 409 `REQUEST_IN_PROGRESS` dù dấu khác.
- **Làm:** test hai luồng song song trên PostgreSQL (như `test_rt07_concurrent_repeated_upload_with_same_key`) với hai tiêu đề khác nhau: luôn một 201 và một 422, đúng 1 cuộc họp. Đỏ trước, rồi sửa nhánh race.
- **Message:** `fix(backend): a concurrent request that reuses an Idempotency-Key with another payload gets 422 like a sequential one (RT-10, BE-05)`

### 5. [x] Smoke Compose kiểm API thật sự chạy 4 process (AD-018, BE-16)
- `docker-compose.yml` nay đặt `API_WORKERS: 4`, nhưng chưa có kiểm tra nào thấy 4 process trong container.
- **Làm:** `smoke_compose.py` đếm process worker của uvicorn trong service `api` (ví dụ `docker compose top api`, hoặc nhãn `pid` trong `/metrics`), báo lỗi nếu khác `API_WORKERS`. Có cờ bỏ qua khi chạy không Docker, như `--skip-docker-logs`.
- **Kiểm tra:** CI `compose-smoke` xanh, log in ra số process.
- **Message:** `test(infra): compose smoke checks that the API runs as many processes as API_WORKERS (AD-018, BE-16)`

### 6. [x] Danh sách cuộc họp trả trạng thái job gần nhất (FE-20, BE-10)
- **Vấn đề:** từ #90, cuộc họp `ready`/`partial` giữ nguyên trạng thái trong lúc chạy lại. `MeetingOut` của `GET /meetings` chỉ có `latest_job_id`, nên danh sách không biết cuộc họp đang được xử lý lại.
- **Làm:** thêm `latest_job_status` (nullable, cùng tập giá trị với `JobOut.status`) vào `MeetingOut`, lấy trong cùng truy vấn danh sách, **không** quay lại N+1 (test số truy vấn như #75). Sinh lại OpenAPI và `schema.d.ts` trong cùng commit.
- **Message:** `feat(backend): the meeting list reports the status of each meeting's latest job without extra queries (FE-20, BE-10)`

### 7. [x] Contract: 409 của sửa transcript, người nói và tóm tắt ghi đúng (BE-16)
- Mô tả 409 của `PATCH /segments/{id}`, `PATCH /speakers/{id}` và `POST /jobs` trong OpenAPI ghi đủ các mã có thể trả (`VERSION_CONFLICT`, `JOB_ALREADY_ACTIVE`, `HAS_USER_EDITS`, `JOB_ALREADY_SUCCEEDED`).
- Thêm test đọc `contracts/error_codes.md`: mọi `code="..."` của `APIError` trong `backend/app` đều có dòng trong bảng (nếu đã có test tương tự thì mở rộng, ghi tên test).
- **Message:** `docs(contracts): 409 responses list every code the routes return and a test keeps error_codes.md complete (BE-16)`

### 8. [x] ADR 0004: trạng thái cuộc họp trong lúc chạy lại (AD-018)
- `docs/adr/0004-meeting-status-during-reruns.md`, theo khuôn ADR 0001–0003:
  - bối cảnh: hai lỗi của Đợt 19, hai điểm chặn của #90;
  - quyết định: cuộc họp giữ `ready`/`partial` khi chạy lại; tóm tắt `pending` theo job đang hoạt động; sửa transcript bị 409 khi job ghi lại transcript; worker khôi phục trạng thái cũ nếu hỏng trước khi ghi transcript mới;
  - phương án đã bỏ (đặt `processing` như trước) và hệ quả;
  - link tới test.
- **Message:** `docs(adr): record how a meeting keeps its status while a rerun is active (AD-018)`

### 9. [x] Runbook: hai sự cố mới và cách truy (RE-018, BE-19)
- Thêm vào `docs/backend/BE-19.md` hai mục: "tóm tắt báo `failed` ngay sau khi bấm tạo lại" và "bản sửa transcript mất sau khi chạy lại". Mỗi mục ghi log `event` nào, truy vấn DB nào, metric nào giúp tìm nguyên nhân. Thử từng bước trên máy, ghi thời gian thật.
- **Message:** `docs(backend): runbook entries for a summary stuck failed during a retry and for transcript edits lost to a rerun (RE-018, BE-19)`

### 10. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Chạy cả backend **trên Postgres**. Ghi số passed, **skipped, xfailed 0**, và số warning.
- Ruff check và format sạch; `python scripts/generate_openapi.py --check` đạt.
- **Message:** `docs(tasks): record 2026-12-02 member B results (G0)`

#### Commit và kết quả kiểm tra

| # | Nội dung | Hash |
|---|---|---|
| 1 | Upload không tiêu đề fingerprint tên file mặc định (RT-10, BE-05) | `d13065e` |
| 2 | Summary pending trong mọi job rerun (BE-10, FE-12) | `e03f713` |
| 3 | Khóa thứ tự sửa transcript và tạo job (BE-10, BE-16) | `9017fda` |
| 4 | Race Idempotency-Key khác payload trả 422 (RT-10, BE-05) | `2dd8014` |
| 5 | Smoke đếm process API theo API_WORKERS (AD-018, BE-16) | `9b3f2a7` |
| 6 | Danh sách meeting trả latest_job_status (FE-20, BE-10) | `f224b7c` |
| 7 | Mô tả mã 409 và kiểm tra danh mục lỗi (BE-16) | `16192ea` |
| 8 | ADR 0004 về trạng thái rerun (AD-018) | `8cffb32` |
| 9 | Runbook cho hai sự cố rerun (RE-018, BE-19) | `ed0cc2a` |
| 10 | Ghi kết quả task hôm nay (G0) | `eb80753` |
| Follow-up | Sửa format của test race Idempotency-Key sau khi gate format phát hiện hai dòng trống cuối file | `4acf4ad` |

- Kiểm tra mục tiêu: `tests/contract/test_error_codes.py tests/unit/test_smoke_compose_failure.py tests/unit/test_idempotency_service.py` → **16 passed**; Ruff check → sạch; Ruff format check trên `app scripts tests` → **171 files already formatted**; OpenAPI drift → đạt; frontend `npm run typecheck` → đạt.
- Integration PostgreSQL: `tests/integration/test_idempotency_payload_postgres.py tests/integration/test_rerun_in_progress_postgres.py` → **13 skipped** trong 14.16 giây, vì PostgreSQL không khả dụng. Docker daemon cũng không chạy nên chưa xác minh Compose smoke.
- Lượt thử toàn bộ `tests/unit tests/contract` chưa đạt do môi trường: **226 passed, 16 skipped, 6 failed, 90 errors, 2 warnings**; pytest gặp `PermissionError` khi tạo/dọn thư mục tạm. Chưa có kết quả backend trên PostgreSQL với 0 skipped/xfail; G0 còn mở.
- Sau mười task commit, gate Ruff format cuối phát hiện hai dòng trống thừa ở cuối test race Idempotency-Key; đã bỏ chúng trong commit follow-up này.

#### Sửa CI của PR #95

- Job `compose-smoke` (`46896360077`, job `143513715003`) báo 5/4 process dù log Uvicorn xác nhận bốn server worker. Bộ đếm cũ tính cả process phụ `multiprocessing.resource_tracker`.
- Tách bộ đếm vào `backend/scripts/count_api_workers.py`: chỉ đếm process `multiprocessing.spawn`/`spawn_main` còn sống thuộc supervisor; với một worker, kiểm tra Uvicorn tại PID 1.
- Test hồi quy bốn worker kèm resource tracker, thiếu một worker và chế độ một worker; chạy cùng test smoke: **9 passed**, Ruff check và format của ba file đạt.
- Hash commit sửa CI: `2c81000`. CI Compose thật xác nhận **4/4 API workers** và smoke E2E đạt (run `46897000851`, job `143515999994`).

#### Đối chiếu checklist sau CI

- Commit được kiểm tra: `2c81000`. Cả sáu workflow của PR #95 đều xanh: backend, frontend, contracts, docker-images, e2e và web-container-e2e.
- [Backend CI trên PostgreSQL 16](https://github.com/TAINGUYENVAN0507/SE2026_Codex/actions/runs/46897000819): **623 passed trong 103.94 giây, 0 failed, 0 skipped, 0 xfailed, 0 warning**; Ruff sạch, **183 files already formatted**. Contracts CI kiểm drift OpenAPI đạt. Kết quả CI này bổ sung cho các lượt local bị lỗi quyền hoặc thiếu PostgreSQL được ghi ở trên; gate kiểm tra của G0 đã đạt.
- Đã tick mục 1, 2, 5, 6, 7, 8, 10 theo kết quả kiểm tra. PR vẫn cần nhóm trưởng review/merge và consumer xác nhận contract.
- Mục 3 và 4 đã có log tái hiện trên code trước sửa (`48a5980`): **2 failed trong 2.97 giây**. Đây là phép tái hiện sau khi fix đã commit; không phải log đã ghi trước các commit ban đầu. Chi tiết và log đỏ: [measurements-2026-12-02](../../docs/backend/measurements-2026-12-02/README.md).
- Mục 9 đã chạy từng bước API/SQL/metric/lọc event trên PostgreSQL 18.6 WSL với pipeline fake. Hai kịch bản đo **5253.128 ms** và **5034.706 ms**, gồm tạo dữ liệu tổng hợp. API qua FastAPI TestClient, không đo HTTP qua mạng hay Compose. [Bảng từng bước và lệnh chạy lại](../../docs/backend/BE-19.md).
- Lượt integration cuối: **15 passed trong 43.35 giây, 0 skipped, 0 xfailed, 0 warning** trên database riêng, chạy tuần tự. Hai ca đo mới được giữ trong test để chạy lại. Đã tick thêm 3, 4, 9 theo bằng chứng này.
- Lịch sử gồm mười task commit và các commit follow-up sửa format/CI/tài liệu; không đạt yêu cầu đúng mười commit. Không viết lại lịch sử đã push.
- Commit cập nhật checklist và bằng chứng CI: `5326178`.
- Commit bổ sung phép đo runbook và log hồi quy đỏ/xanh: commit này.

## Việc chung (không tính commit)

- **Review PR ngày 12-02 của A trong 18 giờ** kể từ lúc A mở, comment trên GitHub.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.
