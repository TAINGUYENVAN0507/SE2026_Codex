# 2026-12-02 · Member C: review và merge #90, #92; hai lỗi mới giao B; chạy lại mutation và coverage; bảng yêu cầu; 247 client trên mặc định mới của Compose; 40 client (Đợt 21, sau hạn nộp)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:**
  - **#90 (B)** sau 5 commit sửa ngày 12-01 và **#92 (A)**: CI xanh 19/19 và 13/13. C gộp `main` `5cd292a` + #90 + #92 rồi chạy trên Linux:
    - Backend trên PostgreSQL 16: **612 passed, 0 skipped, 0 xfailed, 0 warning**. Ruff sạch, OpenAPI không drift.
    - Frontend: lint, format, typecheck, build; 392 passed / 62 file; `gen:api` không drift.
    - E2E trên API thật, mỗi lượt một database mới, `--retries=0`: `summary_fail_once` 1, `summary_fail` 2, `upload` 2, `edit`, `summary-edit`, `delete`, `retention`, `missing-audio`, `export`, `transient_once` 1, `permanent` 1. Tổng 13 passed.
  - Merge `6d6ae10` (#90) rồi `abe90c8` (#92). `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Phạm vi:** sau hạn nộp 11-14. Không đổi code app; chỉ test, bằng chứng, tài liệu.

| # | Việc | Message | Hash |
|---|---|---|---|
| 1 | [x] Hai `xfail` strict trên PostgreSQL, giao B: upload không tiêu đề, cùng key, khác tên file thì phát lại cuộc họp cũ; chạy lại toàn bộ cuộc họp `partial` báo tóm tắt `failed` trong lúc job chờ (2 ca) | `test(backend): from the review of #90, an upload without a title replays the old meeting when only the filename changes, and a full rerun of a partial meeting shows the summary as failed while it runs, on PostgreSQL, marked for B (RT-10, BE-05, BE-10)` | `47f3587` |
| 2 | [x] Chạy lại hai mutant `>` thành `>=` và ma trận 24 mutant trên `abe90c8` | `test(backend): rerun the > to >= mutants and the 24-mutant matrix on main after #90 and #92, all killed (VT-018)` | `6d3da94` |
| 3 | [x] Coverage: bộ retry như ngày 11-12, cả backend trên PostgreSQL, cả pipeline | `test(backend): coverage on main after #90 and #92, retry modules unchanged, backend 90 % and pipeline 94 % (VT-018)` | `ce58c2b` |
| 4 | [x] Ba bảng yêu cầu RE-018, AD-018, VT-018 trong ROADMAP đọc lại từ `abe90c8` (bảng cũ từ 11-25) | `docs(tasks): requirement tables of RE-018, AD-018 and VT-018 read from main abe90c8 after #90 and #92 (RE-018, AD-018, VT-018)` | `cb84416` |
| 5 | [x] Thời gian phản hồi PR tới #92 | `docs(evidence): PR response times through #92, 17/26 within 18 hours and 19/26 within 20 hours (RE-018, AD-018)` | `7fcac10` |
| 6 | [x] 247 client: 4 process (mặc định mới của Compose) và 2 process xen kẽ ABBA ABBA, 8 lượt | `test(backend): 247 clients on the new Compose default of 4 API processes interleaved with 2 processes after #90, 4/4 and faster in every pair (AD-018)` | `017d317` |
| 7 | [x] 40 client có tìm kiếm, 6 lượt | `test(backend): 40 clients with search on main after #90 and #92, 6/6 and 116/118 over 16 days (VT-018)` | `1cec895` |
| 8 | [x] Bản đồ bằng chứng | `docs(evidence): evidence map after #90 and #92, Compose 4-process load, mutation rerun and coverage (RE-018, AD-018, VT-018)` | `7097758` |
| 9 | [x] ROADMAP (kết quả Đợt 20, Đợt 21); giao việc 12-02 cho A, B, C | `docs(tasks): roadmap results of round 20 and assign 2026-12-02, 10 commits each (RE-018, AD-018, VT-018)` | `85d7a90` |
| 10 | [x] Tick, hash | `docs(tasks): record 2026-12-02 member C results (G0)` | commit này |

## Kết quả và điều còn mở

- **Review #90 (lần 2):** hai điểm chặn đã sửa, approve. Ba ghi chú thành việc 1, 2, 3 của B hôm nay (tóm tắt khi chạy lại toàn bộ; kiểm rồi mới ghi khi sửa transcript; tên file trong dấu nội dung).
- **Review #92:** approve. Hai ghi chú thành việc 1, 2 của A hôm nay.
- **Review chéo:** không có. A không review #90; B không review #92.
- **Lỗi của C:** review #92 sau 18,9 giờ, quá hạn 18 giờ (trong 20 giờ).
- **Mutation:** cả hai mutant vẫn KILLED (mutant `can_retry` nay bị 5 test bắt); ma trận 24/24.
- **Coverage:** bộ retry không đổi so với 11-12 (`runner.py` 78 → 79 %). Cả backend 90 %, cả pipeline 94 % (`preprocess.py` 57 %, phần ffmpeg thật chỉ chạy ở test model).
- **247 client:**

  | Cấu hình | p95 upload (s) | Đạt mốc 2,0 s |
  |---|---|---|
  | 4 process, `API_MAX_INFLIGHT=20` (mặc định Compose từ #90) | 1,12 đến 1,20 | 4/4 |
  | 2 process, `API_MAX_INFLIGHT=40` | 1,54 đến 1,73 | 4/4 |

  4 process nhanh hơn ở cả 4 cặp, trung bình 0,50 s. Đo bằng lệnh uvicorn giống Compose, không trong container thật.
- **40 client:** 6/6 (0,38 đến 0,65 s). Gộp 16 ngày: 116/118.
- **Phản hồi PR:** 26/61 có phản hồi của người khác; 17/26 trong 18 giờ, 19/26 trong 20 giờ.
- **Backend (PostgreSQL 16, nhánh `tainguyen` sau commit 1, lượt đo coverage):** **612 passed, 0 skipped, 3 xfailed** (3 ca giao B hôm nay), không có warning trong tóm tắt pytest. Các commit sau chỉ thêm tài liệu và bằng chứng; test tài liệu (`test_docs_utf8.py`, `test_retention_docs_match_config.py`) 11 passed, Ruff sạch.
- **Pipeline:** 318 passed.
- **Postgres riêng của máy đo:** thư mục tạm lại bị xóa; C tạo lại cluster và chạy `pg_ctl` tách khỏi shell.
- **Còn mở:**
  - Hai lượt 40 client trên 1,5 s (11-12, 11-26) và 16 lượt 247 client ngày 11-30 chưa rõ nguyên nhân.
  - Chưa đo tải trong container Compose thật (máy đo không có Docker daemon).
  - Thư mục WAV cũ của harness trong `backend/appdata` trên máy đo. C chưa xóa vì chưa được đồng ý.
