# 2026-12-01 · Member C: review #89 và #90, test bảo vệ cho hai điểm chặn của #90, sửa khi đang chạy lại bị ghi đè, kịch bản fake `summary_fail_once`, 247 client lặp kịch bản 11-30, 40 client (Đợt 20, sau hạn nộp)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `tainguyen`.
- **Số commit:** 5.
- **Điều kiện bắt đầu:**
  - **#89 (A):** C review, CI xanh 12/12. Nhánh đã chứa `main` `72051ff`, nên cây chạy thử chính là cây merge. C chạy trên Linux:
    - Frontend: lint, format, typecheck, build; 385 passed / 60 file, 0 skipped.
    - E2E trên API thật, PostgreSQL 16, worker fake, `--retries=0`, mỗi lượt một database mới: `summary_fail` 2, `upload` 2, `edit`, `summary-edit`, `delete`, `retention`, `missing-audio`, tổng 9 passed.
    - Merge `176d1c0`; `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
  - **#90 (B):** C yêu cầu sửa, **chưa merge** (chi tiết ở mục Kết quả). CI đỏ ở `frontend/test` vì cần bản dịch nằm trong #89.
- **Phạm vi:** sau hạn nộp 11-14. Không đổi code app; chỉ test, công cụ đo (fake pipeline), bằng chứng.

| # | Việc | Message | Hash |
|---|---|---|---|
| 1 | [x] Test bảo vệ trên PostgreSQL và unit: tạo lại tóm tắt trên cuộc họp `partial` phải báo `pending` tới khi job xong; production phải từ chối `JWT_SECRET` của `.env.example`. Cả hai xanh trên `main`, đỏ trên #90. Lỗi có từ trước: sửa đoạn thoại hoặc tên người nói khi job chạy lại từ `asr` đang chờ được 200 rồi bị ghi đè (2 ca `xfail` strict, giao B) | `test(backend): guards from the review of #90 (a summary retry on a partial meeting stays pending, production refuses the example JWT secret) and an edit while a transcript rerun is queued is overwritten on PostgreSQL, marked for B (BE-10, BE-16)` | `797c7c2` |
| 2 | [x] Kịch bản fake `summary_fail_once`: job tóm tắt đầu của cuộc họp lỗi, job chạy lại thành công, để A viết E2E nhánh tạo lại thành công | `test(pipeline): fake scenario summary_fail_once fails the first summary of a meeting and lets a rerun succeed, so an E2E can check a successful summary retry (FE-12, BE-10)` | `f32437b` |
| 3 | [x] 247 client lặp đúng kịch bản 11-30 (1 và 2 process xen kẽ, 8 lượt) trên cluster Postgres cũng vừa tạo lại, ghi thêm nguồn điện và tần số CPU; 40 client có tìm kiếm, 6 lượt | `test(backend): 247 clients repeat the 2026-11-30 run on a freshly created Postgres cluster, 2 processes pass 3/4 so the new cluster does not explain that day, and 40 clients with search after #89 (AD-018, VT-018)` | `5ebc8d1` |
| 4 | [x] Bản đồ bằng chứng, ROADMAP (kết quả Đợt 19, Đợt 20), thời gian phản hồi PR tới #90; giao việc 12-01 | `docs(evidence): evidence map, PR response times and roadmap after #89 and the review of #90; assign 2026-12-01 (RE-018, AD-018, VT-018)` | `394501e` |
| 5 | [x] Tick, hash | `docs(tasks): record 2026-12-01 member C results (G0)` | commit này |

## Kết quả và điều còn mở

- **Review #89:** không có điểm chặn. Hai ghi chú thành việc của A hôm nay: câu `IDEMPOTENCY_KEY_REUSED` chỉ nói về tải lên; chưa có E2E nhánh tạo lại tóm tắt thành công.
- **Review #90: yêu cầu sửa.** Hai điểm chặn, đều tái hiện trên PostgreSQL 16:

  | Điểm chặn | `main` | `main` + #89 + #90 |
  |---|---|---|
  | `GET /meetings/{id}`, `GET /summary` ngay sau khi nhận job tóm tắt cho cuộc họp `partial` | `processing`, `pending` | `partial`, `failed` |
  | `Settings(ENVIRONMENT="production", JWT_SECRET=<giá trị .env.example>)` | từ chối (31 ký tự) | **nhận** (68 ký tự) |

  - Điểm chặn 1 đến từ `bb24611`: giao diện chỉ poll tóm tắt khi `pending`, nên nút "Tạo lại tóm tắt" hiện lại ngay và tóm tắt mới không tự hiện.
  - Điểm chặn 2 một phần do đề bài 11-30 của C chỉ ghi "≥ 32 byte".
  - Lỗi có từ trước, nay dễ gặp hơn với #90 (transcript hiện trong lúc chạy lại): sửa đoạn thoại khi job từ `asr` đang chờ vẫn được 200 rồi bị worker ghi đè.
- **Review chéo:** không có. B không review #89; A chưa có PR mới để B review.
- **Lỗi của C:** review #89 sau 20,3 giờ, quá hạn 18 giờ. #90 được review sau 3,0 giờ.
- **247 client (lặp kịch bản 11-30):**

  | Cấu hình | 12-01 | 11-30 | 11-28 |
  |---|---|---|---|
  | 1 process | 0/4 (2,51 đến 2,58 s) | 0/4 (2,37 đến 4,18 s) | không đo |
  | 2 process | 3/4 (1,74 đến 2,28 s) | 0/4 (2,71 đến 2,96 s) | 4/4 (1,57 đến 1,91 s) |

  - Cluster Postgres hôm nay cũng vừa tạo lại mà 2 process đạt 3/4, upload trung bình phía server 0,63 đến 0,76 s (ngang 11-28). **Giả thuyết "cluster mới làm chậm" bị bác.** Nguyên nhân ngày 11-30 vẫn chưa rõ.
  - Từ hôm nay `run.sh` ghi nguồn điện (cắm sạc suốt buổi), power profile (`balanced`) và tần số CPU mỗi lượt.
  - Compose vẫn mặc định 1 process. Nhóm trưởng quyết định mặc định 4 process (`API_MAX_INFLIGHT=20`), giao B việc 4.
- **40 client:** 6/6 đạt (0,37 đến 0,55 s). Gộp 15 ngày: 110/112.
- **Phản hồi PR:** 25/59 PR có phản hồi của người khác; 17/25 trong 18 giờ, 18/25 trong 20 giờ.
- **Backend (PostgreSQL 16, nhánh `tainguyen` sau 4 commit):**
  - **597 passed, 0 skipped, 7 xfailed, 0 warning.** 7 xfailed: 5 ca giao B ngày 11-30 (#90 sửa, chưa merge) và 2 ca mới giao B hôm nay.
  - Chạy với `backend/appdata` tạm cất đi rồi trả lại. Ruff check và format sạch.
- **Pipeline:** 318 unit passed, ruff sạch. Nhánh `tainguyen` merge với #90 không có conflict (`git merge-tree`).
- **Postgres riêng của máy đo:** thư mục tạm lại bị xóa, C tạo lại cluster lúc 12:04. Giữa buổi server tắt không có log shutdown (bị dừng cùng shell khởi động nó); C khởi động lại tách khỏi shell, dữ liệu còn nguyên.
- **Còn mở:**
  - Hai lượt 40 client trên 1,5 s (11-12, 11-26) chưa rõ nguyên nhân.
  - 16 lượt 247 client trượt ngày 11-30 chưa rõ nguyên nhân.
  - Thư mục WAV cũ của harness trong `backend/appdata` trên máy đo. C chưa xóa vì chưa được đồng ý.
