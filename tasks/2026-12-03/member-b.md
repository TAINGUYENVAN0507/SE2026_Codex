# 2026-12-03 · Member B: khóa giữ tới khi tạo job khi có `Idempotency-Key`, test khóa ở đường người nói, chờ khóa có giới hạn, đường lỗi của upload, test song song chạy lặp (Đợt 22, sau hạn nộp)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Số commit:** 10, **đúng 10**. Ngày 12-02 PR #95 có 15 commit (5 commit thêm sau tick). Sửa sau khi tick thì gộp vào commit của việc đó trước khi mở PR (`git rebase` trên nhánh của mình **trước khi push**), hoặc ghi lý do trong file này.
- **Điều kiện bắt đầu:** #95 (B) và #94 (A) đã vào `main` (`1f7bd98`, `f126de2`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Backend trên PostgreSQL 16: **625 passed, 0 skipped, 0 xfailed**, không warning. Ruff sạch, OpenAPI không drift.
  - Frontend 401 passed; E2E trên API thật 35 test ở 5 kịch bản đều đạt.
  - `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
  - CI `compose-smoke` của #95 in `API workers: 4/4 process`.
- **Review #95 (C):** việc 1, 2, 4, 6, 7 đúng đề. Việc 3 còn một lỗ (việc 1 hôm nay).
- **Gỡ ngược từng bản sửa của #95** (`docs/evidence/vt-018/mutation-2026-12-03/`): 6/7 mutant bị bắt; **R04 sống** (bỏ khóa ở `PATCH` người nói, không test nào đỏ).
- **Review chéo:** A không review #95.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng.
- **Hạn:** mở PR trong ngày 12-03. Không phụ thuộc PR của A.

## Bước 0
```bash
git checkout haquang && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**: `uv run pytest ... 2>&1 | Out-File -Encoding utf8 <file>`.

## Việc

### 1. [x] Chạy lại có `Idempotency-Key` giữ khóa cuộc họp tới khi job được tạo (BE-10, BE-16)
- **Hash:** `3f10a59`
- **Lỗi (C tái hiện ngày 12-03 trên PostgreSQL):** `retry_meeting_job` khóa hàng `meetings`, rồi `db.commit()` sau `check_or_start`. Commit đó nhả khóa, nên bước kiểm `HAS_USER_EDITS` và việc tạo job không còn được che. Request chạy lại có key dừng sau bước kiểm, `PATCH` đoạn thoại chạy qua với 200, rồi job được tạo với 202. Bản sửa sẽ bị ghi đè.
- **Test:** `test_a_keyed_rerun_keeps_the_meeting_lock_until_its_job_is_committed` trong `test_rerun_in_progress_postgres.py`, đang `xfail(strict=True)`.
- **Sửa:** khóa lại hàng sau commit idempotency (C đã thử: cả file xanh), hoặc đổi thứ tự để không commit giữa lúc khóa và lúc tạo job. Giải thích lựa chọn trong commit body. **Bỏ dấu xfail.**
- **Message:** `fix(backend): a rerun with an Idempotency-Key holds the meeting lock until its job is committed (BE-10, BE-16)`

### 2. [x] Test khóa ở đường đổi tên người nói (BE-10, VT-018)
- **Hash:** `02f46f5`
- **Vấn đề:** mutant R04 (bỏ `.with_for_update()` ở `PATCH /speakers/{id}`) sống: test khóa của #95 chỉ chạy đường sửa đoạn thoại.
- **Làm:** test hai kết nối riêng cho đổi tên người nói, giống `test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock`. Chạy lại ma trận của C:
  ```bash
  python3 scripts/mutation_matrix.py docs/evidence/vt-018/mutation-2026-12-03/mutants-95.json --cwd backend \
    --tests <5 file như README của C> <file test mới nếu tách riêng> --out docs/evidence/vt-018/mutation-2026-12-03/02-reverse-95-after-b.json
  ```
  Kết quả phải **7/7 KILLED**. Lưu log cạnh file JSON.
- **Message:** `test(backend): a speaker rename and a rerun are serialized by the meeting lock, 7 of 7 reverse mutants caught (BE-10, VT-018)`

### 3. [x] Chờ khóa có giới hạn: quá hạn trả 503 `SERVICE_UNAVAILABLE` (BE-16, RE-018)
- **Hash:** `cf95f29`
- **Vấn đề:** từ #95, `PATCH` đoạn thoại, người nói và `POST /jobs` chờ khóa hàng cuộc họp **không giới hạn**. Một transaction treo giữ khóa sẽ giữ luôn các request khác và kết nối DB của chúng.
- **Làm:**
  - **Test đỏ trước** trên PostgreSQL: kết nối riêng giữ `SELECT ... FOR UPDATE` trên cuộc họp; `PATCH` đoạn thoại phải trả **503 `SERVICE_UNAVAILABLE` kèm `Retry-After`** trong thời gian giới hạn + 1 s. Ghi log đỏ.
  - Sửa bằng `SET LOCAL lock_timeout` cho ba đường (cấu hình mới, ví dụ `DB_LOCK_TIMEOUT_MS`, mặc định 5000; đưa vào `.env.example`), bắt lỗi hết hạn khóa của Postgres và trả 503 như `app/core/admission.py`.
  - SQLite (test unit) bỏ qua `lock_timeout`, không được lỗi.
- **Message:** `fix(backend): edits and reruns wait for the meeting lock for a bounded time and answer 503 with Retry-After (BE-16, RE-018)`

### 4. [x] Đường lỗi của upload: dọn file, nhả key, gửi lại cùng key được (RT-10, BE-05)
- **Hash:** `b68289a`
- **Vấn đề:** `services/meetings/upload.py` 72 %. Các dòng 124–128 (lưu file lỗi), 140–145 (probe lỗi bất ngờ), 261–267 (DB lỗi sau khi đã lưu file) chưa có test.
- **Làm:** trên PostgreSQL, mỗi đường một test: ép lỗi (monkeypatch storage, probe, `db.commit`), kiểm
  - thư mục của cuộc họp không còn trên đĩa;
  - bản ghi `idempotency_keys` không ở `processing`;
  - gửi lại **cùng key, cùng file** sau khi hết lỗi thì nhận 201 và đúng 1 cuộc họp.
- Nếu test đỏ thì sửa trong cùng commit, ghi log đỏ.
- **Message:** `test(backend): upload failures remove the stored file and free the Idempotency-Key for a retry (RT-10, BE-05)`

### 5. [x] `segments.py` và `speakers.py`: test hoặc bỏ các dòng chưa chạy (BE-16)
- **Hash:** `e255405`
- `segments.py` 86 % (dòng 102, 109, 115, 139, 198–205), `speakers.py` 90 % (137, 185–190). Đọc từng dòng: đường có thể xảy ra thì thêm test; không thể xảy ra thì bỏ và ghi lý do trong commit body.
- **Message:** `test(backend): cover the remaining branches of the segment and speaker edit routes (BE-16)`

### 6. [x] Test song song chạy lặp 20 lần, không flaky (VT-018)
- **Hash:** `9191a50`
- Các test hai kết nối của #95 và việc 1–3 dùng `Event` và `sleep(0.2)`. Chạy riêng các test đó **20 lần** trên PostgreSQL (ví dụ `pytest --count=20` với `pytest-repeat` qua `uv run --with`, hoặc vòng lặp shell), ghi số pass/fail và thời gian vào `docs/backend/measurements-2026-12-03/`.
- Nếu có lần fail: sửa test (chờ theo điều kiện thay vì `sleep`), chạy lại 20 lần.
- **Message:** `test(backend): the two-connection lock tests pass 20 runs in a row on PostgreSQL (VT-018)`

### 7. [x] Contract: 503 của ba đường có khóa (BE-16)
- **Hash:** `a2469e4`
- OpenAPI của `PATCH /segments/{id}`, `PATCH /speakers/{id}`, `POST /jobs` ghi 503 `SERVICE_UNAVAILABLE` (việc 3). Mở rộng `test_conflict_responses_document_all_edit_and_rerun_codes` (hoặc test mới) kiểm cả 503. Sinh lại `openapi.json` và `frontend/src/api/schema.d.ts` trong cùng commit nếu đổi.
- **Message:** `docs(contracts): the edit and rerun routes document 503 when the meeting lock is busy (BE-16)`

### 8. [x] ADR 0004: phần khóa (AD-018)
- **Hash:** `df5dfe4`
- Bổ sung `docs/adr/0004-meeting-status-during-reruns.md`: thứ tự khóa (hàng cuộc họp trước), vì sao không commit giữa lúc khóa và lúc tạo job (việc 1), giới hạn chờ (việc 3), phương án đã bỏ (khóa ở mức bảng, advisory lock). Link tới test.
- **Message:** `docs(adr): record the meeting row lock order, the idempotency commit and the lock timeout (AD-018)`

### 9. [x] Runbook: request sửa treo vì chờ khóa (RE-018, BE-19)
- **Hash:** `390ce4b`
- Mục mới trong `docs/backend/BE-19.md`: triệu chứng (sửa transcript lâu rồi 503), truy vấn `pg_locks`/`pg_stat_activity` tìm transaction giữ khóa, log `event` và metric liên quan. Thử từng bước trên máy, ghi thời gian thật.
- **Message:** `docs(backend): runbook entry for edits that wait on the meeting lock (RE-018, BE-19)`

### 10. [x] Tick, hash (G0)
- **Hash:** commit này
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Chạy cả backend **trên Postgres**. Ghi số passed, **skipped, xfailed 0**, và số warning.
- Ruff check và format sạch; `python scripts/generate_openapi.py --check` đạt.
- **Message:** `docs(tasks): record 2026-12-03 member B results (G0)`

## Việc chung (không tính commit)

- **Review PR ngày 12-03 của A trong 18 giờ** kể từ lúc A mở, comment trên GitHub.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.

## Kết quả thực hiện

- Đúng 10 commit trên `haquang`, nền `0dd3158`; hash việc 1–9 ghi ở từng mục, việc 10 là commit này. Người dùng đã duyệt phạm vi file dùng chung, tạo commit, push nhánh và mở PR; không tự merge.
- **Gate cuối trên Linux container, PostgreSQL 16.15: 640 passed, 0 failed, 0 skipped, 0 xfailed, 0 warning trong 373,56 giây.** Coverage toàn backend 94,08%; `segments.py` và `speakers.py` 100%, upload 96,81%. [Log và số đo](../../docs/backend/measurements-2026-12-03/README.md).
- Ruff check/format sạch; `python scripts/generate_openapi.py --check` đạt. Sinh lại type API không drift; typecheck frontend đạt. Không thêm dependency, không đổi schema DB hoặc migration. Ba đường có khóa trả 503 `SERVICE_UNAVAILABLE`, `Retry-After: 2` khi hết hạn.
- Việc 2: ma trận đúng nguồn sau việc 1–2 có baseline 29 test, **7/7 KILLED**; R04 bị test speaker hai kết nối bắt. Đo thêm trên nguồn cuối: baseline 37 test, cũng 7/7 KILLED. [Bằng chứng](../../docs/evidence/vt-018/mutation-2026-12-03/README.md).
- Việc 6: **20 lượt x 9 ca = 180 passed, 0 failed/skip/xfail**, không retry; tổng 181,119 giây. Chờ PostgreSQL xác nhận khóa thay vì sleep cố định.
- Lượt Windows: 636 passed, 4 skipped vì Linux/symlink/IPv6. Lượt Linux đầu: 639 passed, 1 failed do test admission có sẵn phụ thuộc thời gian thực (0,477 s thay vì tối thiểu 0,5 s). Sửa riêng test bằng Event và đồng hồ giả trong commit 6; test đó đạt thêm 20/20 lượt. Gate Linux cuối đạt toàn bộ, giữ log đỏ để đối chiếu.
- Runbook đã chạy nguyên SQL tìm blocker, kiểm event/metric, timeout rồi rollback và gửi lại 200. Số đo thật nằm trong `runbook.json`; không phải benchmark tải hoặc phép đo chất lượng AI.
- Kiểm tra từng phiên bản commit trên bản sao độc lập: việc 1: 10 test; việc 2: 2; việc 3: 51; việc 4: 9; việc 5: 31; việc 6: 17; việc 7: 49; việc 9: 1. Ruff sạch ở cả 9 phiên bản. Nguồn cuối khớp manifest SHA-256 chuẩn hóa xuống dòng.
- **Phạm vi:** backend, tài liệu backend và đúng các file dùng chung của task đã được người dùng duyệt; không sửa implementation frontend/pipeline hoặc file sinh bằng tay. Dữ liệu test tổng hợp, DB/storage QA riêng; không dùng dữ liệu phát triển.
- **Review chéo:** kiểm tra GitHub trước khi chốt: chưa có PR mở từ `vantuong`, nên chưa thực hiện review PR A ngày 12-03. Consumer A còn cần xác nhận phần contract trong PR của B; nhóm trưởng review và merge.
