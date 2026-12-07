# 2026-12-04 · Member B: worker không ghi đè bản sửa tóm tắt và công việc, `version` tăng khi worker đổi nội dung, test khóa có hạn giờ, đo tranh chấp khóa (Đợt 23, sau hạn nộp)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Số commit:** 10, **đúng 10**. Nếu API đổi schema, chạy `npm run gen:api` và đưa `frontend/src/api/schema.d.ts` vào **cùng commit** đó.
- **Điều kiện bắt đầu:** #97 (B) và #98 (A) đã vào `main` (`171bab7`, `a704f48`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Backend trên PostgreSQL 16: **640 passed, 0 skipped, 0 xfailed**. Ruff sạch, OpenAPI không drift.
  - Frontend 413 passed; E2E trên API thật 36 test ở 5 kịch bản đều đạt.
  - `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Review #97 (C):** approve, 10 việc đúng đề, đúng 10 commit. Ma trận gỡ ngược #95 lên 7/7.
- **Review chéo:** A review #97 sau 3,6 giờ, trong hạn. B không review #98.
- **Gỡ ngược từng bản sửa của #97** (`docs/evidence/vt-018/mutation-2026-12-04/`): 5/7 bị bắt; Q05, Q06 sống (việc 4); Q02 làm test treo thay vì fail (việc 3).
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng.
- **Hạn:** mở PR trong ngày 12-04. Không phụ thuộc PR của A.

## Bước 0
```bash
git checkout haquang && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**: `uv run pytest ... 2>&1 | Out-File -Encoding utf8 <file>`.

## Việc

### 1. [x] Worker không ghi đè bản sửa tóm tắt lưu cùng lúc; `version` tăng khi worker đổi nội dung (BE-10, BE-16)
- **Commit:** `97f00fb`.
- **Lỗi (C tái hiện ngày 12-04 trên PostgreSQL):** `persist_summary` đọc `summaries`, quyết định "người dùng đã sửa chưa" theo `content != ai_content`, rồi ghi `content` mà không khóa hàng và không kiểm `version`. Bản sửa commit giữa lúc worker đọc và lúc worker ghi bị ghi đè bằng bản AI; `version` vẫn là 2.
- **Test:** `test_a_summary_edit_saved_while_the_worker_writes_a_new_summary_is_kept` trong `test_summary_edit_during_persist_postgres.py`, đang `xfail(strict=True)`. C đã thử `with_for_update()` ở câu đọc tóm tắt của persister: test xanh.
- **Sửa:**
  - khóa hàng tóm tắt khi worker đọc (hoặc UPDATE có điều kiện theo `version`), giải thích lựa chọn trong commit body;
  - khi worker **đổi** `content` (người dùng chưa sửa), tăng `version`, để request sửa mang `version` cũ nhận 409 `VERSION_CONFLICT` thay vì ghi bản sửa của nội dung cũ lên bản AI mới. Thêm test cho ca này.
- **Bỏ dấu xfail.**
- **Message:** `fix(backend): the worker locks the summary it rewrites and bumps its version, so a concurrent edit is kept (BE-10, BE-16)`

### 2. [x] Worker không xóa công việc người dùng vừa sửa (BE-10, BE-16)
- **Commit:** `bc3dc5e`.
- **Vấn đề (C đọc code ngày 12-04, chưa tái hiện):** `persist_summary` chọn công việc AI có `version == 1`, rồi `db.delete` từng dòng theo `id`. `PATCH` công việc dùng UPDATE có điều kiện theo `version`. Bản sửa commit giữa hai bước đó (version 1 → 2) vẫn bị xóa.
- **Làm:** **test đỏ trước** trên PostgreSQL, hai kết nối, ép đúng thứ tự như test của C ở việc 1; ghi log đỏ. Sửa (khóa hàng khi chọn, hoặc `DELETE ... WHERE version = 1` ở mức SQL), ghi lý do. Nếu test xanh ngay thì ghi "không tái hiện được" kèm log, giữ test.
- **Message:** `fix(backend): the worker only removes AI action items that are still unedited when it deletes them (BE-10, BE-16)`

### 3. [x] Test khóa có hạn giờ riêng (VT-018)
- **Commit:** `44e78e9`.
- **Vấn đề (C, ma trận ngày 12-04):** với mutant bỏ `lock_timeout`, test chờ khóa **treo vô hạn** (C phải ngắt kết nối Postgres sau 18 phút). Test đúng ra phải **fail nhanh**.
- **Làm:** mọi test hai kết nối và test hết hạn khóa có giới hạn thời gian của chính nó (ví dụ `future.result(timeout=...)` cho mọi request, hoặc `pytest-timeout` với `@pytest.mark.timeout`). Chạy lại ma trận `mutants-97.json` của C, ghi thời gian mỗi mutant; không mutant nào quá 2 phút.
- **Message:** `test(backend): lock tests carry their own deadline and fail fast when the lock timeout is removed (VT-018)`

### 4. [x] Mutant còn sống của #97 (VT-018)
- **Commit:** `e539784`.
- Ma trận của C: 5/7 KILLED. Hai mutant sống:
  - **Q05** (bỏ `populate_existing=True` khi khóa lại): sau commit, `expire_on_commit` mặc định đã làm mới object, nên có thể tương đương. Chứng minh bằng test (đổi cuộc họp ở kết nối khác giữa commit và lúc khóa lại, kiểm giá trị đọc được), hoặc thêm test bắt được.
  - **Q06** (file quá lớn không dọn thư mục): test đường lỗi upload chỉ ép lỗi lưu file chung. Thêm ca ép `FileTooLargeError` (đặt `MAX_UPLOAD_MB` nhỏ hoặc monkeypatch storage), kiểm thư mục cuộc họp không còn và key được nhả.
- Chạy lại ma trận, lưu `02-reverse-97-after-b.json` và log. Mục tiêu: mọi mutant không tương đương đều KILLED.
- **Message:** `test(backend): every non-equivalent reverse mutant of #97 is caught (VT-018)`

### 5. [x] Metric hết hạn chờ khóa xuất hiện trên `/metrics` khi chạy nhiều process (BE-16, RE-018)
- **Commit:** `6c4c060`.
- `meeting_lock_timeouts_total` là `Counter` của `prometheus_client`. Kiểm khi `PROMETHEUS_MULTIPROC_DIR` được đặt (Compose chạy 4 process): gây một lần hết hạn khóa, `GET /metrics` có giá trị 1. Nếu không có, sửa cách đăng ký metric.
- **Message:** `test(backend): the meeting lock timeout counter is exported in multiprocess mode (BE-16, RE-018)`

### 6. [x] Đo tranh chấp khóa trên một cuộc họp (RE-018, BE-16)
- **Commit:** `5f40bdc`.
- Script trong `backend/scripts/` (hoặc test đánh dấu riêng): 20 request song song `PATCH` 20 đoạn khác nhau của **cùng** cuộc họp trên PostgreSQL, 4 process API như Compose. Ghi: số 200 / 409 / 503 / 500, p50, p95, thời gian chờ khóa dài nhất. **0 lỗi 500.**
- Lưu kết quả vào `docs/backend/measurements-2026-12-04/`.
- **Message:** `test(backend): twenty concurrent segment edits on one meeting finish without a 500 and their lock waits are measured (RE-018, BE-16)`

### 7. [x] Contract: `PUT /summary` và `PATCH` công việc (BE-16)
- **Commit:** `c91c4c9`.
- OpenAPI ghi 409 `VERSION_CONFLICT` kèm `details.current.version` cho cả trường hợp worker vừa ghi bản mới (việc 1). Mở rộng test contract 409 của #95.
- **Message:** `docs(contracts): summary and action item conflicts document that a rerun can bump the version (BE-16)`

### 8. [x] ADR 0004: bản sửa tóm tắt và công việc khi chạy lại (AD-018)
- **Commit:** `8e51426`.
- Bổ sung: worker giữ bản sửa của người dùng; khóa và tăng `version` khi worker đổi nội dung; phương án đã bỏ (chặn sửa tóm tắt khi có job tóm tắt đang chạy). Link tới test.
- **Message:** `docs(adr): record how summary and action item edits survive a rerun (AD-018)`

### 9. [x] Runbook: bản sửa tóm tắt bị mất sau khi tạo lại (RE-018, BE-19)
- **Commit:** `774bebd`.
- Mục mới trong `docs/backend/BE-19.md`: triệu chứng, so `content`/`ai_content`/`version` trong DB, log `event` của persister, cách xác nhận bằng `edit_events`. Thử từng bước, ghi thời gian thật.
- **Message:** `docs(backend): runbook entry for a summary edit lost to a rerun (RE-018, BE-19)`

### 10. [x] Tick, hash (G0)
- **Commit:** commit này.
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Chạy cả backend **trên Postgres**. Ghi số passed, **skipped, xfailed 0**, và số warning.
- Ruff check và format sạch; `python scripts/generate_openapi.py --check` đạt.
- **Message:** `docs(tasks): record 2026-12-04 member B results (G0)`

## Việc chung (không tính commit)

- **Review PR ngày 12-04 của A trong 18 giờ** kể từ lúc A mở, comment trên GitHub.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.

## Tiến độ kiểm chứng trong phiên làm việc

Đã triển khai và kiểm chứng toàn bộ tiêu chí kỹ thuật; ghi hash thật của commit 1–9
ở từng mục, commit G0 tự ghi "commit này" theo phân công. Người dùng đã duyệt đúng
[kế hoạch 10 commit](../../docs/backend/measurements-2026-12-04/commit-plan.md), phạm vi
file dùng chung, push `haquang` và mở PR vào `main`. Không sửa lịch sử hoặc tạo commit
rỗng. Phần nghiệm thu/merge vẫn chờ CI, consumer xác nhận contract và nhóm trưởng review.

| Tiêu chí | Kết quả đã chạy |
|---|---|
| Worker ghi summary đồng thời với bản sửa | Log đỏ trước sửa; khóa summary, tăng version khi đổi nội dung; 409 kèm current.version và lưu lại bằng version mới; bản sửa commit trước được giữ |
| Worker xóa action item vừa sửa | Log đỏ trên hai kết nối PostgreSQL; DELETE có điều kiện version=1 giữ hàng vừa lên version 2; giữ cả công việc người dùng tạo |
| Deadline riêng và gỡ ngược #97 | Baseline 70 passed, 7/7 KILLED; Q02 60.600 s, không ngắt kết nối thủ công; tất cả mutant dưới 120 s |
| Q05/Q06 | Test identity map và FileTooLargeError đều bắt mutant; file nguồn phục hồi nguyên byte |
| Metric multiprocess | Timeout thật ở một process; ba process scrape đều thấy meeting_lock_timeouts_total=1 |
| 20 PATCH, 4 process, cùng meeting | Hai lượt đều 20 mã 200, 0 mã 409/503/500, 20 audit event, các segment version 2; lượt có 132 mẫu khóa: p50 480.462 ms, p95 579.630 ms, chờ khóa dài nhất quan sát 202.914 ms |
| Contract, ADR, runbook | OpenAPI/type sinh lại, test contract đạt; runbook đối chiếu content/ai_content/version, event JSON và audit; số đo từng bước đã lưu |
| Toàn backend Linux/PostgreSQL 16 | 653 passed, 0 skipped, 0 xfailed, 0 warning, 335.24 s |
| Toàn backend Windows/PostgreSQL 16 | 650 passed, 3 skipped do nền tảng, 0 xfailed, 0 warning; ba test đó đều đạt trên Linux |
| Kiểm tra khác | Ruff check/format, OpenAPI --check, gen:api không drift, typecheck frontend, git diff --check đạt |

[Bằng chứng và cách chạy lại](../../docs/backend/measurements-2026-12-04/README.md).
Khoảng chờ khóa là cận dưới đo bằng pg_stat_activity với mẫu cách ít nhất 2 ms;
thời gian SQL lấy khóa lớn nhất cùng lượt là 205.985 ms, gồm round-trip SQL. Không coi
phép đo localhost là benchmark container Compose.

Việc chung: đã kiểm tra PR đang mở của A bằng GitHub connector, chưa thấy PR ngày
12-04 để review chéo. Giữ việc này mở; không tự tạo hoặc đăng review khi chưa có PR.
