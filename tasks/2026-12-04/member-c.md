# 2026-12-04 · Member C: review và merge #97, #98; worker ghi đè bản sửa tóm tắt; gỡ ngược bản sửa của #97; 247 client và A/B trước/sau #97; 40 client; chạy lại test khóa trên Linux (Đợt 23, sau hạn nộp)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:**
  - **#97 (B)** CI 17/17, **#98 (A)** CI 13/13. C gộp `main` `0dd3158` + #97 + #98 rồi chạy trên Linux:
    - Backend trên PostgreSQL 16: **640 passed, 0 skipped, 0 xfailed**. Ruff sạch, OpenAPI không drift.
    - Frontend: lint, format, typecheck, build; 413 passed / 67 file; `gen:api` không drift. Coverage dòng 89,01 %, nhánh 85,08 %.
    - E2E trên API thật, mỗi lượt một database mới, `--retries=0`: `slow` 31, `permanent` 1, `transient_once` 1, `summary_fail` 2, `summary_fail_once` 1. Tổng 36 passed.
  - Merge `171bab7` (#97) rồi `a704f48` (#98). `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Phạm vi:** sau hạn nộp 11-14. Không đổi code app; chỉ test, bằng chứng, tài liệu.

| # | Việc | Message | Hash |
|---|---|---|---|
| 1 | [x] `xfail` strict trên PostgreSQL, giao B: worker ghi tóm tắt mới đè bản sửa tóm tắt lưu cùng lúc. Đã kiểm test xanh với một bản sửa thử | `test(backend): from the review of #97, a summary edit saved while the worker writes a new summary is overwritten, on PostgreSQL, marked for B (BE-10, BE-16)` | `a7b0f67` |
| 2 | [x] Thời gian phản hồi PR tới #98 | `docs(evidence): PR response times through #98, 20/30 within 18 hours and 22/30 within 20 hours, A cross-reviewed #97 in 3.6 hours (RE-018, AD-018)` | `5d0c579` |
| 3 | [x] Gỡ ngược từng bản sửa của #97 (7 mutant đặt trước khi chạy) | `test(backend): undo each fix of #97 one at a time, 5 of 7 caught, the lock timeout mutant hangs the tests instead of failing them (VT-018)` | `c7f603c` |
| 4 | [x] Coverage cả bộ backend, frontend và các file #97 sửa | `test(backend): coverage on main after #97 and #98, backend 92 % with segments.py at 100 % and upload.py at 91 %, frontend 89 % lines and 85.1 % branches (VT-018)` | `7c40330` |
| 5 | [x] 40 client, 1 process và 4 process xen kẽ, 12 lượt | `test(backend): 40 clients with search after #97 and #98, 1 process 6/6 and 4 processes 6/6 and faster in every pair, slower than 12-03 on a busier machine, 128/130 over 18 days (VT-018)` | `192e9a5` |
| 6 | [x] 247 client trên 4 process, 6 lượt; A/B xen kẽ trước/sau #97, 8 lượt | `test(backend): 247 clients on 4 processes after #97 and #98, 4/6 on a busier machine, and an interleaved A/B with main before #97 shows no difference from the code (AD-018)` | `d6fef8e` |
| 7 | [x] Chạy lại 20 lượt 5 test hai kết nối của B trên Linux | `test(backend): the two-connection lock tests of #97 pass 20 runs in a row on Linux as well, 180 passed (VT-018)` | `f6ccd17` |
| 8 | [x] Bản đồ bằng chứng | `docs(evidence): evidence map after #97 and #98, 247 clients with the A/B against main before #97, 40 clients, reverse mutants, coverage and lock test repeats (RE-018, AD-018, VT-018)` | `d26ab76` |
| 9 | [x] ROADMAP (kết quả Đợt 22, Đợt 23); giao việc 12-04 cho A, B | `docs(tasks): roadmap results of round 22 and assign 2026-12-04, 10 commits each (RE-018, AD-018, VT-018)` | `ec6b8b3` |
| 10 | [x] Tick, hash | `docs(tasks): record 2026-12-04 member C results (G0)` | commit này |

## Kết quả và điều còn mở

- **Review #97:** approve, 10 việc đúng đề, đúng 10 commit. Bỏ ba chỗ kiểm ở route là đúng (schema strip rồi mới kiểm độ dài).
- **Review #98:** approve, 10 việc đúng đề, đúng 10 commit. Hai ghi chú a11y thành việc 1, 2 của A hôm nay.
- **Review chéo:** A review #97 sau 3,6 giờ, trong hạn. B không review #98.
- **Lỗi mới (có từ trước #97):** worker đọc tóm tắt rồi ghi `content` không khóa và không kiểm `version`; bản sửa lưu xen giữa bị ghi đè, `version` vẫn là 2. Cùng dạng ở công việc (chưa tái hiện, giao B viết test đỏ trước).
- **Gỡ ngược bản sửa của #97:** 5/7 bị bắt. Q05 (`populate_existing`) và Q06 (file quá lớn) sống. Q02 (bỏ `lock_timeout`) làm test treo; C ngắt hai kết nối Postgres (sau 18 phút và 129 giây) để lượt chạy kết thúc.
- **Coverage:** backend 92 % (640 passed, 1 xfailed là test của C); frontend dòng 89,01 %, nhánh 85,08 %; pipeline không đổi (94 %).
- **247 client (4 process):** **4/6**, p95 upload 1,25 đến 3,59 s (12-03: 6/6). A/B xen kẽ: trước #97 trung bình 1,77 s (2/4 đạt), sau #97 1,79 s (4/4 đạt). Mức chậm do máy, không do #97; tiến trình nào gây ra chưa xác định.
- **40 client:** 1 process 6/6 (0,42 đến 1,18 s); 4 process 6/6 (0,25 đến 0,59 s), nhanh hơn ở cả 6 cặp. Chuỗi 1 process gộp 18 ngày: 128/130.
- **Test khóa chạy lặp trên Linux:** 20/20 lượt, 180 passed.
- **Phản hồi PR:** 30/67 có phản hồi của người khác; 20/30 trong 18 giờ, 22/30 trong 20 giờ.
- **Backend trên nhánh `tainguyen`** (PostgreSQL 16, lượt đo coverage sau commit 1–3): **640 passed, 0 skipped, 1 xfailed** (test giao B). Các commit sau chỉ thêm tài liệu và bằng chứng.
- **Còn mở:**
  - Hai lượt 40 client trên 1,5 s (11-12, 11-26), lượt 247 client chậm ngày 11-30 và hôm nay chưa rõ nguyên nhân phía máy.
  - Chưa đo tải trong container Compose thật.
  - Thư mục WAV cũ của harness trong `backend/appdata` trên máy đo. C chưa xóa vì chưa được đồng ý.
