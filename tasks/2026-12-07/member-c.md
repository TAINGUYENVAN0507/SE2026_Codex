# 2026-12-07 · Member C: review và merge #100, #101; test chờ khóa khi xóa công việc; vòng 409 của công việc; gỡ ngược bản sửa của #100; 247 client với A/B `max_connections` và lượt chờ máy nghỉ; 40 client; tranh chấp khóa trên Linux (Đợt 24, sau hạn nộp)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:**
  - **#100 (B)** CI 17/17, **#101 (A)** CI 13/13. C gộp `main` `e0fee97` + #100 + #101 (`5f7fd4c`) rồi chạy trên Linux:
    - Backend trên PostgreSQL 16: **653 passed, 0 skipped, 0 xfailed**. Ruff sạch, OpenAPI không drift.
    - Frontend: lint, format, typecheck, build; 423 passed / 70 file; `gen:api` không drift. Coverage dòng 89,59 %, nhánh 85,21 %.
    - E2E trên API thật, mỗi lượt một database mới, `--retries=0`: `slow` 32, `permanent` 1, `transient_once` 1, `summary_fail` 2, `summary_fail_once` 1. Tổng 37 passed.
  - Merge `e86da93` (#100) rồi `13a8c8e` (#101). `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Phạm vi:** sau hạn nộp 11-14. Không đổi code app; chỉ test, bằng chứng, tài liệu, và script đo của C.

| # | Việc | Message | Hash |
|---|---|---|---|
| 1 | [x] Test PostgreSQL: bản sửa công việc **chưa commit** lúc worker xóa; DELETE đợi khóa rồi bỏ qua hàng đã sửa. Xanh trên `main`, đỏ với cách xóa trước #100 | `test(backend): from the review of #100, the worker's action item delete waits for an uncommitted edit and then keeps it, on PostgreSQL (BE-10, BE-16)` | `bea74e5` |
| 2 | [x] `it.fails` giao A: công việc bị sửa ở nơi khác, sau 409 và tải lại, lưu vẫn gửi version cũ | `test(frontend): from the review of #101, a task edited elsewhere answers 409 again after the reload, so the draft cannot be saved, marked for A (FE-12, FE-16)` | `1a6afd6` |
| 3 | [x] Thời gian phản hồi PR tới #101; script đọc qua 100 PR đầu | `docs(evidence): PR response times through #101, the script now reads past the first 100 PRs, 20/32 within 18 hours, C reviewed #101 only after 48.6 hours (RE-018, AD-018)` | `8ae57b2` |
| 4 | [x] Gỡ ngược từng bản sửa của #100 (9 mutant đặt trước khi chạy) | `test(backend): undo each fix of #100 one at a time, 8 of 9 caught and none hangs, populate_existing on the summary lock survives (VT-018)` | `e47dad0` |
| 5 | [x] 40 client, 1 process và 4 process xen kẽ, 12 lượt | `test(backend): 40 clients with search after #100 and #101, 1 process 6/6 and 4 processes 6/6 and faster in every pair, 134/136 over 19 days (VT-018)` | `09b7023` |
| 6 | [x] Script tranh chấp khóa của B, 5 lượt trên Linux | `test(backend): B's twenty concurrent segment edits on one meeting rerun 5 times on Linux, 100/100 answered 200 with no 500 or 503 and the longest lock wait at 698 ms (RE-018, BE-16)` | `efabccc` |
| 7 | [x] 247 client 6 lượt; A/B `max_connections` 8 lượt; chờ máy nghỉ 4 lượt | `test(backend): 247 clients on 4 processes after #100 and #101, 2/6, then a max_connections A/B and a cool-down run that rule out the database, its settings and leftover load (AD-018)` | `5f886e3` |
| 8 | [x] Coverage và bản đồ bằng chứng | `docs(evidence): evidence map and coverage after #100 and #101, 247 clients with the max_connections A/B and the cool-down runs, 40 clients, reverse mutants, lock contention on Linux, PR response times (RE-018, AD-018, VT-018)` | `2957855` |
| 9 | [x] ROADMAP (kết quả Đợt 23, Đợt 24); giao việc 12-07 cho A, B | `docs(tasks): roadmap results of round 23 and assign 2026-12-07, 10 commits each (RE-018, AD-018, VT-018)` | `a6ed8cb` |
| 10 | [x] Tick, hash | `docs(tasks): record 2026-12-07 member C results (G0)` | commit này |

## Kết quả và điều còn mở

- **Review #100:** approve. 10 việc đúng đề, đúng 10 commit. B đổi test của C từ "bản sửa còn" sang "bản sửa cũ nhận 409 rồi lưu lại được". Cách này đúng với đề việc 1.
- **Review #101:** approve. 10 việc đúng đề, đúng 10 commit. Một lỗi trải nghiệm (vòng 409 của công việc), không mất dữ liệu; giao A.
- **Review chéo và thời gian:**
  - A review #100 sau 21,0 giờ (quá hạn).
  - B không review #101.
  - Không ai review hay merge trong 12-05 và 12-06. Nhóm trưởng approve #101 sau 48,6 giờ và merge #100 sau 70,2 giờ.
- **Gỡ ngược bản sửa của #100:** 8/9 bị bắt, không lượt nào treo (12-04 phải ngắt kết nối tay). R02 (`populate_existing` ở khóa tóm tắt) sống, giao B.
- **Đọc code:** worker khóa hàng tóm tắt không có `lock_timeout`; giao B viết test đỏ trước.
- **Coverage:** backend 92 % (654 passed); frontend dòng 89,59 %, nhánh 85,21 % (423 passed cộng 1 `it.fails`); pipeline 94 %.
- **40 client:** 1 process 6/6 (0,53 đến 0,66 s); 4 process 6/6 (0,26 đến 0,48 s), nhanh hơn ở cả 6 cặp. Chuỗi 1 process gộp 19 ngày: 134/136.
- **247 client (4 process):** **2/6** (1,44 đến 2,54 s).
  - Hai lượt đầu nhanh; mọi lượt sau ở mức chậm, upload trung bình phía server 0,91 đến 1,03 s, so với 0,56 s.
  - A/B `max_connections` 100/300: 0/8, 300 nhanh hơn ở cả 4 cặp.
  - Chờ load dưới 3 trước mỗi lượt: 0/4.
  - Đã loại database lớn dần, `max_connections`, load còn lại. Nguyên nhân chưa rõ.
- **Tranh chấp khóa trên Linux:** 5 lượt × 20 PATCH, 100/100 trả 200, 0 lỗi 500 hay 503, chờ khóa lâu nhất 698 ms (hạn 5000 ms).
- **Phản hồi PR:** 32/70 có phản hồi của người khác; 20/32 trong 18 giờ, 22/32 trong 20 giờ.
- **Còn mở:**
  - Mức chậm của 247 client sau hai lượt đầu. Lần đo sau C ghi nhiệt độ CPU mỗi lượt.
  - Chưa đo tải trong container Compose thật (giao B).
  - Thư mục WAV cũ của harness trong `backend/appdata` trên máy đo. C chưa xóa vì chưa được đồng ý.
