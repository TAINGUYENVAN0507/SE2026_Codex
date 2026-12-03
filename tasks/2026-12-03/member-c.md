# 2026-12-03 · Member C: review và merge #94, #95; khóa nhả sớm khi có `Idempotency-Key`; gỡ ngược bản sửa của #95; coverage; container Compose 4 process; 247 và 40 client (Đợt 22, sau hạn nộp)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:**
  - **#95 (B)** và **#94 (A)**: CI xanh 13/13 mỗi PR. C gộp `main` `48a5980` + #95 + #94 rồi chạy trên Linux:
    - Backend trên PostgreSQL 16: **625 passed, 0 skipped, 0 xfailed**, không warning. Ruff sạch, OpenAPI không drift.
    - Frontend: lint, format, typecheck, build; 401 passed / 65 file; `gen:api` không drift.
    - E2E trên API thật, mỗi lượt một database mới, `--retries=0`: `slow` 30, `permanent` 1, `transient_once` 1, `summary_fail` 2, `summary_fail_once` 1. Tổng 35 passed.
  - Merge `1f7bd98` (#95) rồi `f126de2` (#94). `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Phạm vi:** sau hạn nộp 11-14. Không đổi code app; chỉ test, bằng chứng, tài liệu.

| # | Việc | Message | Hash |
|---|---|---|---|
| 1 | [x] `xfail` strict trên PostgreSQL, giao B: chạy lại có `Idempotency-Key` commit giữa lúc khóa và lúc tạo job, bản sửa chen vào được. Đã kiểm test xanh với một bản sửa thử | `test(backend): from the review of #95, a rerun with an Idempotency-Key releases the meeting lock before it checks for edits, on PostgreSQL, marked for B (BE-10, BE-16)` | `d386231` |
| 2 | [x] Thời gian phản hồi PR tới #95 | `docs(evidence): PR response times through #95, 18/28 within 18 hours and 20/28 within 20 hours, #94 reviewed late at 20.9 hours (RE-018, AD-018)` | `0163f8e` |
| 3 | [x] Gỡ ngược từng bản sửa của #95 (7 mutant đặt trước khi chạy) | `test(backend): undo each fix of #95 one at a time, 6 of 7 caught and the speaker rename lock untested (VT-018)` | `a12f86e` |
| 4 | [x] Coverage cả bộ backend, frontend và các file #95 sửa | `test(backend): coverage on main after #95 and #94, backend 91 %, frontend 89 % lines and 84.9 % branches, files touched by #95 listed (VT-018)` | `78bf560` |
| 5 | [x] Container Compose thật chạy 4 process (log `compose-smoke` của #95) | `docs(evidence): the Compose container runs 4 API processes, read from the compose-smoke job of #95 (AD-018)` | `545a0b0` |
| 6 | [x] 247 client trên 4 process (mặc định Compose), 6 lượt | `test(backend): 247 clients on the Compose default of 4 API processes after #95 and #94, 6/6 between 1.05 and 1.29 s (AD-018)` | `545ebc4` |
| 7 | [x] 40 client, 1 process và 4 process xen kẽ, 12 lượt | `test(backend): 40 clients with search after #95 and #94, 1 process 6/6 and the 4-process Compose default 6/6 and faster in every pair, 122/124 over 17 days (VT-018)` | `eb6d917` |
| 8 | [x] Bản đồ bằng chứng | `docs(evidence): evidence map after #95 and #94, Compose container process count, 247 and 40 clients, reverse mutants and coverage (RE-018, AD-018, VT-018)` | `0231f98` |
| 9 | [x] ROADMAP (kết quả Đợt 21, Đợt 22); giao việc 12-03 cho A, B, C | `docs(tasks): roadmap results of round 21 and assign 2026-12-03, 10 commits each (RE-018, AD-018, VT-018)` | `4fc717f` |
| 10 | [x] Tick, hash | `docs(tasks): record 2026-12-03 member C results (G0)` | commit này |

## Kết quả và điều còn mở

- **Review #95:** approve. Việc 1, 2, 4, 6, 7 đúng đề. Việc 3 còn lỗ khóa khi có key (việc 1 của B hôm nay). 15 commit thay vì đúng 10.
- **Review #94:** approve, 10 việc đúng đề, đúng 10 commit. Ghi chú: danh sách chưa dùng `latest_job_status` (việc 1, 2 của A hôm nay).
- **Review chéo:** không có. A không review #95; B không review #94.
- **Lỗi của C:** review #94 sau 20,9 giờ, **quá 20 giờ**.
- **Gỡ ngược bản sửa của #95:** 6/7 bị bắt. R04 (bỏ khóa ở `PATCH` người nói) sống; giao B.
- **Coverage:** backend 91 % (625 passed, 1 xfailed là test của C); frontend dòng 89,00 %, nhánh 84,93 % (ngưỡng 88 / 83); pipeline không đổi (94 %). `speakers.py` 90 % mà R04 vẫn sống.
- **Container Compose:** CI `compose-smoke` của #95 in `API workers: 4/4 process`. Lần đầu có bằng chứng container thật chạy 4 process; tải vẫn chưa đo trong container.
- **247 client (4 process):** 6/6, p95 upload 1,05 đến 1,29 s. Không chậm đi sau #95.
- **40 client:** 1 process 6/6 (0,40 đến 0,64 s); 4 process 6/6 (0,24 đến 0,29 s), nhanh hơn ở cả 6 cặp. Chuỗi 1 process gộp 17 ngày: 122/124.
- **Phản hồi PR:** 28/64 có phản hồi của người khác; 18/28 trong 18 giờ, 20/28 trong 20 giờ.
- **Backend trên nhánh `tainguyen`** (PostgreSQL 16, lượt đo coverage sau commit 1–3): **625 passed, 0 skipped, 1 xfailed** (test giao B), không warning. Các commit sau chỉ thêm tài liệu và bằng chứng.
- **Postgres riêng của máy đo:** thư mục tạm lại bị xóa; C tạo lại cluster.
- **Còn mở:**
  - Hai lượt 40 client trên 1,5 s (11-12, 11-26) và lượt 247 client chậm ngày 11-30 chưa rõ nguyên nhân.
  - Chưa đo tải trong container Compose thật.
  - Thư mục WAV cũ của harness trong `backend/appdata` trên máy đo. C chưa xóa vì chưa được đồng ý.
