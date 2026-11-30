# 2026-11-30 · Member C: `Idempotency-Key` dùng lại với nội dung khác, chạy lại thất bại làm ẩn transcript, 247 client trượt mốc ở cả hai bản, 40 client (Đợt 19, sau hạn nộp)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số commit:** 5.
- **Điều kiện bắt đầu:**
  - C review #86 (B) và #87 (A); CI xanh 19/19 và 12/12.
  - C gộp hai PR với `main` rồi chạy lại trên Linux trước khi merge:
    - Backend trên PostgreSQL 16 nghe IPv4 và IPv6: 593 passed, 0 skipped, 0 xfailed, 0 warning. Ruff sạch, OpenAPI không drift.
    - Frontend: lint, format, typecheck, 377 passed, build, `gen:api` không drift.
    - E2E trên API thật: `missing-audio` 1, `upload` 2, `retention` 1, `summary-edit` 1, `export` 1, `delete-account` 1, đều đạt. Không có `backend/appdata` trong worktree sạch.
  - Merge `6bf1f6d` (#86) rồi `e9e8816` (#87). `main` sau merge giống hệt bản đã chạy (diff 0 dòng).
- **Phạm vi:** sau hạn nộp 11-14. Không đổi code app; chỉ test, công cụ đo, bằng chứng.

| # | Việc | Message | Hash |
|---|---|---|---|
| 1 | [x] Test PostgreSQL: cùng `Idempotency-Key` với tiêu đề khác, file khác (`POST /meetings`) và `from_stage` khác (`POST /jobs`) đang được phát lại response cũ (3 ca `xfail` strict, giao B). Ca bảo vệ: thử lại đúng nội dung vẫn phát lại, không tạo thêm | `test(backend): the same Idempotency-Key with another title, file or from_stage replays the old response on PostgreSQL, marked for B; an identical retry still replays (RT-10, BE-05)` | `41d2862` |
| 2 | [x] Test PostgreSQL: lần chạy lại hỏng ở `preprocess`, hoặc file mất sau khi API đã nhận job, làm cuộc họp `ready` thành `failed` và `GET /transcript` trả rỗng (2 ca `xfail` strict, giao B) | `test(backend): a rerun that fails before writing a new transcript turns a ready meeting failed and hides its transcript on PostgreSQL, marked for B (BE-10, BE-16)` | `0c9687c` |
| 3 | [x] 247 client: 1 và 2 process xen kẽ, 8 lượt; trước/sau #86 xen kẽ ở 2 process, 8 lượt. 40 client có tìm kiếm, 6 lượt | `test(backend): 247 clients on 1 and 2 API processes and before and after #86 interleaved, all over 2.0 s on both builds, and 40 clients with search on main after #86 and #87 (AD-018, VT-018)` | `3b4338f` |
| 4 | [x] Bản đồ bằng chứng, ROADMAP (kết quả Đợt 18, Đợt 19), thời gian phản hồi PR tới #87; giao việc 11-30 | `docs(evidence): evidence map, PR response times and roadmap after #86 and #87; assign 2026-11-30 (RE-018, AD-018, VT-018)` | `783c243` |
| 5 | [x] Tick, hash | `docs(tasks): record 2026-11-30 member C results (G0)` | commit này |

## Kết quả và điều còn mở

- **Review #86:** không có điểm chặn. Hai lỗi P2 có từ trước (Idempotency-Key, chạy lại hỏng) và một P3 (`JWT_SECRET` mẫu) thành việc của B hôm nay.
- **Review #87:** không có điểm chặn. P3: các màn sửa không hiện số giây của `Retry-After`; chưa có E2E cho tạo lại tóm tắt sau khi audio hết hạn. Thành việc của A.
- **Review chéo:** A review #86 sau 3,1 giờ, trong hạn, trên GitHub. B không review #87.
- **Lỗi của C:** C review hai PR sau 43,0 và 39,5 giờ, quá hạn 18 giờ.
- **247 client:**

  | Bản / cấu hình | p95 upload | Đạt mốc 2,0 s |
  |---|---|---|
  | `main`, 1 process | 2,37 đến 4,18 s | 0/4 |
  | `main`, 2 process | 2,71 đến 2,96 s | 0/4 |
  | Trước #86, 2 process (xen kẽ với dòng dưới) | 2,70 đến 2,80 s | 0/4 |
  | `main`, 2 process (xen kẽ với dòng trên) | 2,78 đến 3,04 s | 0/4 |

  - Bản trước #86 có cùng `backend/app` đạt 4/4 ngày 11-28, hôm nay cũng trượt, nên phần chậm chung (khoảng 1 s) không do #86. `main` chậm hơn ở 3/4 cặp, trung bình 0,16 s; chưa đủ để kết luận.
  - 40 client cùng buổi không chậm.
  - Cluster Postgres riêng của máy đo được tạo lại hôm nay (thư mục tạm cũ bị xóa). C chưa kiểm giả thuyết đó; nguyên nhân chưa rõ.
- **40 client:** 6/6 đạt (0,49 đến 0,63 s). Gộp 14 ngày: 104/106.
- **Phản hồi PR:** 23/56 PR có phản hồi của người khác; 16/23 trong 18 giờ, 17/23 trong 20 giờ.
- **Backend (PostgreSQL 16, nhánh `tainguyen` sau 4 commit):**
  - **594 passed, 0 skipped, 5 xfailed, 0 warning.** 5 xfailed là các ca giao B.
  - Chạy với `backend/appdata` tạm cất đi rồi trả lại.
  - Ruff sạch.
- **Còn mở:**
  - 247 client trượt mốc ở mọi cấu hình hôm nay, chưa rõ nguyên nhân.
  - Hai lượt 40 client trên 1,5 s (11-12, 11-26) chưa rõ nguyên nhân.
  - Thư mục WAV cũ của harness trong `backend/appdata` trên máy đo. C chưa xóa vì chưa được đồng ý.
