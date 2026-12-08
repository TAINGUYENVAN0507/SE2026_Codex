# 2026-12-07 · Member B: hạn giờ test theo marker, mutant còn sống của #100, worker chờ khóa tóm tắt có giới hạn, bất biến "không mất bản sửa" khi sửa song song với worker, tải trong container Compose (Đợt 24, sau hạn nộp)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Số commit:** 10, **đúng 10**. Nếu API đổi schema, chạy `npm run gen:api` và đưa `frontend/src/api/schema.d.ts` vào **cùng commit** đó.
- **Điều kiện bắt đầu:** #100 (B) và #101 (A) đã vào `main` (`e86da93`, `13a8c8e`). C gộp hai PR với `main` `e0fee97` rồi chạy trên Linux trước khi merge:
  - Backend trên PostgreSQL 16: **653 passed, 0 skipped, 0 xfailed**. Ruff sạch, OpenAPI không drift.
  - Frontend 423 passed; E2E trên API thật 37 test ở 5 kịch bản đều đạt.
  - `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Review #100 (C):** approve, 10 việc đúng đề, đúng 10 commit. Ma trận gỡ ngược #97 lên 7/7, Q02 fail bằng deadline.
- **Review chéo:** A review #100 sau 21,0 giờ (quá hạn). **B không review #101** (lần thứ ba liên tiếp không review PR của A).
- **C thêm hôm nay:** test bản sửa công việc **chưa commit** lúc worker xóa (DELETE phải đợi khóa); xanh trên `main`, đỏ khi đưa bước xóa về cách cũ.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng.
- **Hạn:** mở PR trong ngày 12-07. Không phụ thuộc PR của A.

## Bước 0
```bash
git checkout haquang && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**: `uv run pytest ... 2>&1 | Out-File -Encoding utf8 <file>`.

## Việc

### 1. [x] Hạn giờ SQL cho test nhiều kết nối theo marker, không theo danh sách tên file (VT-018)
- **Vấn đề (C, review #100):** `tests/integration/conftest.py` đặt `statement_timeout=3s` theo `CONCURRENT_TEST_MODULES`, một danh sách tên file viết tay. File test nhiều kết nối mới mà quên thêm thì lại có thể treo như Q02 ngày 12-04.
- **Sửa:** marker (ví dụ `@pytest.mark.pg_concurrent`, đăng ký trong `pyproject.toml`), fixture đọc marker. Thêm test kiểm: mọi file dưới `tests/` có `ThreadPoolExecutor` hoặc `threading.Thread` và chạy trên PostgreSQL đều có marker.
- Chạy lại Q02 của `mutants-97.json`: vẫn fail trong 2 phút.
- **Message:** `test(backend): the SQL deadline for multi-connection tests follows a marker, and a test checks every threaded test carries it (VT-018)`

### 2. [x] Mutant còn sống của #100 (VT-018)
- C gỡ ngược 9 chỗ sửa của #100 ngày 12-07 (`docs/evidence/vt-018/mutation-2026-12-07/`): **8/9 KILLED**, không lượt nào treo.
- **R02 sống:** bỏ `.execution_options(populate_existing=True)` ở câu khóa hàng tóm tắt trong `persist_summary`. Không test nào nạp hàng tóm tắt vào session của worker trước câu khóa. Cùng dạng Q05 của #97, B đã bắt bằng `test_relocking_refreshes_a_meeting_loaded_after_the_idempotency_commit`.
- Thêm test bắt được R02 (nạp tóm tắt trong cùng session, đổi ở kết nối khác, rồi persist), hoặc chứng minh tương đương với cách worker gọi hàm, ghi trong README của B.
- Chạy lại ma trận `mutants-100.json` của C, lưu JSON và log.
- **Message:** `test(backend): every non-equivalent reverse mutant of #100 is caught (VT-018)`

### 3. [x] Worker chờ khóa tóm tắt có giới hạn (BE-10, BE-16)
- **Vấn đề (C đọc code ngày 12-07):** `persist_summary` khóa hàng tóm tắt bằng `with_for_update()` **không có `lock_timeout`** (API dùng `acquire_meeting_lock` có hạn 5 giây, worker thì không). Một transaction giữ hàng tóm tắt lâu (ví dụ phiên psql khi làm runbook) làm worker đợi vô hạn, job đứng ở `running`.
- **Làm:** test đỏ trước trên PostgreSQL: kết nối khác giữ `SELECT ... FOR UPDATE` trên hàng tóm tắt, worker persist phải kết thúc trong thời gian giới hạn. Sửa: worker đặt `lock_timeout` (cấu hình riêng hoặc dùng `DB_LOCK_TIMEOUT_MS`), hết hạn thì job được thử lại như lỗi tạm thời, không mất kết quả AI và không ghi nửa chừng. Ghi lý do trong commit body.
- **Message:** `fix(backend): the worker waits for the summary row lock for a bounded time and retries the job instead of hanging (BE-10, BE-16)`

### 4. [x] Bất biến "không mất bản sửa" khi sửa song song với worker (BE-10, BE-16, VT-018)
- Test hoặc script trên PostgreSQL: trong khi worker chạy `persist_summary` cho cùng cuộc họp, 10 request `PUT /summary` và 10 `PATCH` công việc chạy song song (luồng hoặc process).
- Kiểm sau cùng: không có 500; mỗi request 200 có đúng một `edit_events`; bản sửa được 200 cuối cùng của tóm tắt chính là `content` trong DB **hoặc** worker đã tăng `version` sau nó (khi đó request sau phải nhận 409); mọi công việc `version > 1` còn nguyên.
- Chạy 20 lượt; ghi số 200 / 409 / 503 / 500 mỗi lượt.
- **Message:** `test(backend): concurrent summary and task edits during a worker persist are either kept or refused with 409, never lost, over 20 runs (BE-10, BE-16, VT-018)`

### 5. [x] Đo tải trong container Compose thật (RE-018, AD-018)
- **Còn mở từ Đợt 21:** chưa có lượt tải nào chạy **vào API trong container** (`docker compose up`, 4 process). Máy C không có Docker daemon.
- Thêm chế độ `--base-url` cho `backend/scripts/load_vt018.py` (không tự khởi động API, chỉ chạy client và đọc `/metrics`). Chạy 247 client và 40 client, mỗi loại 3 lượt, vào Compose trên máy B. Ghi CPU, RAM, Docker version, giới hạn tài nguyên container.
- Không sửa `docker-compose.yml` trừ khi cần để đo; nếu sửa thì ghi rõ trong commit body.
- **Message:** `test(backend): 247 and 40 clients against the API inside the Compose containers, 3 runs each (RE-018, AD-018)`

### 6. [x] Tranh chấp khóa trên Linux (RE-018, BE-16)
- Script `measure_segment_contention.py` của B (#100 việc 6) chạy trên Windows và trong container. C chạy lại 5 lượt trên Linux ngày 12-07 (xem `docs/evidence/vt-018/contention-2026-12-07/`).
- Mở rộng script: thêm tùy chọn `--kind summary` (20 `PUT /summary` cùng `version`: đúng 1 lượt 200, 19 lượt 409) và `--kind action-items` (20 `PATCH` 20 công việc khác nhau: 20 lượt 200). Ghi p50, p95, 0 × 500.
- **Message:** `test(backend): the contention harness also covers summary and task edits, one 200 and nineteen 409 for the summary (RE-018, BE-16)`

### 7. [x] Contract: lỗi worker hết hạn chờ khóa (BE-16)
- Sau việc 3, job thử lại vì hết hạn chờ khóa phải hiện rõ ở `GET /jobs/{id}` (ví dụ `error.code` hoặc `stage_status`). Ghi vào OpenAPI và test contract. Nếu không đổi schema thì ghi trong ADR vì sao.
- **Message:** `docs(contracts): a job retried after a summary lock timeout is visible in the job status (BE-16)`

### 8. [x] ADR 0004: worker và khóa có giới hạn (AD-018)
- Bổ sung: vì sao worker cũng cần `lock_timeout`; thứ tự khóa (hàng tóm tắt, rồi DELETE công việc) và vì sao không gây deadlock với `PUT /summary` và `PATCH` công việc. Link tới test.
- **Message:** `docs(adr): record the bounded lock wait of the worker and the lock order of a summary persist (AD-018)`

### 9. [x] Runbook: job đứng ở `running` vì chờ khóa (RE-018, BE-19)
- Mục mới trong `docs/backend/BE-19.md`: tìm transaction đang giữ khóa (`pg_locks`, `pg_blocking_pids`), log của worker, cách xử lý an toàn. Thử từng bước, ghi thời gian thật.
- **Message:** `docs(backend): runbook entry for a job stuck waiting on a row lock (RE-018, BE-19)`

### 10. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Gate: ruff, pytest toàn bộ trên PostgreSQL (**skipped 0** trên Linux), OpenAPI không drift. Ghi số passed.
- **Message:** `docs(tasks): record 2026-12-07 member B results (G0)`

## Việc chung (không tính commit)

- **Review PR ngày 12-07 của A trong 18 giờ** kể từ lúc A mở, comment trên GitHub. B đã không review #94, #98, #101.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.

## Kết quả ngày 2026-12-07

| Việc | Commit | Bằng chứng |
|---|---|---|
| 1 | `6bb5354` | 35 test qua. Q02 làm 5 test đỏ trong 23,102 giây. |
| 2 | `7b3f20e` | Baseline 62 test qua. Bắt đủ 9/9 mutant, gồm R02. |
| 3 | `4998173` | Hai ca giữ khóa đỏ trước sửa và xanh sau sửa. Worker thử lại từ checkpoint. |
| 4 | `7b38426` | 20 lượt, 201 phản hồi 200, 199 phản hồi 409, 0 phản hồi 503 và 500. |
| 5 | `864c846` | Compose 4 tiến trình API. Cả ba lượt 40 client có p95 upload ≤ 1,5 s. Cả ba lượt 247 client vượt mốc, từ 4,2575 đến 8,7301 s. Sáu lượt không có lỗi request. |
| 6 | `a6349df` | Linux có 1 phản hồi 200 và 19 phản hồi 409 cho cùng tóm tắt, 20 phản hồi 200 cho công việc và 20 cho đoạn thoại. |
| 7 | `1b2d4b3` | Hai test contract qua. Công bố `SUMMARY_LOCK_TIMEOUT` và `next_run_at`, sinh lại OpenAPI và kiểu frontend. |
| 8 | `c116a53` | ADR 0004 giải thích thứ tự khóa, rollback và checkpoint. |
| 9 | `06ab305` | Thực hành runbook trên PostgreSQL 16.15, quan sát khóa, job tự thử lại và hoàn tất. |
| 10 | commit này | Linux và PostgreSQL 16.15 có 682 test qua, 0 skipped, 0 xfailed. Ruff và OpenAPI đạt. Frontend qua typecheck và sinh kiểu API lại không thay đổi diff. |

[Chi tiết kiểm thử, lệnh và kết quả đo](../../docs/backend/measurements-2026-12-07/README.md).

Kiểm tra GitHub trong ngày chưa thấy PR mở từ nhánh `vantuong` để review chéo.

Mã lỗi ở commit 3 được bổ sung vào danh mục contract tại commit 7. Kết quả
gate trên đây áp dụng cho cây mã có đủ hai commit.
