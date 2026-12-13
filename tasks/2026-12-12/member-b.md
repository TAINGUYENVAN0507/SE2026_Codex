# 2026-12-12 · Member B · Độ tin cậy của phép đo tải

Nhánh `haquang` · lịch 100 commit backend, mục 059–072.

| STT | Xong | Task ID | Nội dung | Commit |
|---:|:---:|---|---|---|
| 059 | [x] | BE-19 | Phân biệt method với route template | `c0535dc` |
| 060 | [x] | BE-19, AD-018 | Một POST và bốn GET phải đếm là 1 upload và 4 search phía server | `bf50c27` |
| 061 | [x] | VT-018, AD-018 | Script dùng 1,5 s cho 40 client, 2,0 s cho 247 | `c56c07e` |
| 062 | [x] | AD-018 | CLI chạy ở chế độ nghiệm thu trả exit code lỗi nếu upload trượt, kể cả khi poll kéo p95 gộp xuống | `bfd375a` |
| 063 | [x] | RE-018 | Client dừng giữa upload/poll tạo verdict không đủ mẫu | `49bbc5a` |
| 064 | [x] | BE-19 | Khởi động lại API giữa hai scrape làm counter giảm | `83562d8` |
| 065 | [x] | BE-19 | Hai process nhận GET/POST trên cùng route | `ce9e844` |
| 066 | [x] | BE-19 | Hai run liên tiếp có số request khác nhau | `ca59023` |
| 067 | [x] | RE-018 | Từ raw.csv tái tính p50/p95 cho POST/GET và đối chiếu summary.json | `2db4f17` |
| 068 | [x] | BE-04, RE-018 | Mở rộng profiler hiện có để tách fingerprint, storage, probe và transaction | `6c89b9b` |
| 069 | [x] | BE-16, RE-018 | Ghi mức CPU/RAM thực dùng theo service trong lúc đo cùng timestamp và image ID | `c0288d0` |
| 070 | [x] | BE-16, AD-018 | Thu số kết nối PostgreSQL, pool wait và admission wait ở cùng cửa sổ upload | `18cbeae` |
| 071 | [x] | BE-19, AD-018 | Một ví dụ từ raw và summary giải thích p95 upload, p95 gộp, số lỗi, số search sai và điều kiện kết luận | `2bc5ec5` |
| 072 | [x] | G0 | Ghi kết quả ngày 12/12 và các mục còn mở | `commit này` |

## Kiểm tra

- Đã chạy Ruff check và format --check trên backend (loại .pytest-tmp bị Windows chặn).
- python -m pytest theo từng nhóm trong thân commit. Nhóm load_harness, admission_control và metrics có 54 ca đạt, 3 bỏ qua trên Windows (affinity, /proc, symlink). Hai ca nhiều process đều đạt, ba ca release_load đạt. Tổng kết toàn bộ suite ghi ở phân công 13/12.
- Đã tái hiện test_latency_targets_are_bucket_bounds thất bại trước bản sửa 059.
- Compose riêng, API 4 process, PostgreSQL 16, fake worker. Lượt host1 có 40 POST, 160 GET tìm kiếm, 200 GET poll khớp cả hai phía. p95 upload 1,4207 giây. Có mẫu CPU, RAM, kết nối và histogram thời gian chờ. Xem [cách đọc](../../docs/backend/BE-19-2026-12-12.md).
- Thực hiện bù ngày 13/12. Lịch riêng của B là nguồn phân công vì main chưa có file ngày 12/12.

Chưa push hoặc mở PR. CI và review của nhóm trưởng còn chờ.
