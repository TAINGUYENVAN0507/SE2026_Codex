# 2026-12-13 · Member B · Vận hành Compose và quyền riêng tư

Nhánh `haquang` · lịch 100 commit backend, mục 073–086.

| STT | Xong | Task ID | Nội dung | Commit |
|---:|:---:|---|---|---|
| 073 | [x] | BE-16, AD-018 | Chạy A/B xen kẽ client trên host và trong mạng Compose với cùng API, DB, volume sạch và payload | `95789bb` |
| 074 | [x] | RE-018, AD-018 | So 247 upload có và không có bốn lượt search/client | `10992cf` |
| 075 | [x] | RE-018 | Giữ cấu hình dịch vụ, thay điều kiện khởi động; đo lượt đầu và sau warm-up | `6b401b0` |
| 076 | [x] | BE-04, RE-018 | So audio tổng hợp ở nhiều kích thước trên cùng thời lượng khi khả thi | `d9e065c` |
| 077 | [x] | BE-16, AD-018 | A/B giới hạn inflight theo process trong ngân sách DB | `b532b6e` |
| 078 | [x] | BE-05, VT-018 | Cho client riêng poll job đang chạy khi nhóm còn lại upload | `9dce999` |
| 079 | [x] | BE-04, AD-018 | Đối chứng probe thật và cố định trên PostgreSQL, tách thời gian commit | `0d6626b` |
| 080 | [x] | BE-16, RE-018 | Sau một lượt chạm ngưỡng admission, cho tải về 40 client | `99990f1` |
| 081 | [x] | G0 | Bổ sung gate gitleaks theo quy tắc repo, quyền đọc tối thiểu | `7bec9b0` |
| 082 | [x] | BE-08, BE-16 | Trên Compose riêng, ngắt rồi khôi phục PostgreSQL giữa job | `7bc3856` |
| 083 | [x] | BE-18, BE-19 | Dùng canary tổng hợp qua proxy/API/worker và quan sát log container sau lỗi rồi retry | `8c83e5c` |
| 084 | [x] | BE-18, AD-018 | DB tổng hợp có nhiều meeting và key | `ef6a535` |
| 085 | [x] | BE-16, AD-018 | Ghi cấu hình, số đo, tải dùng được và phần chưa giải thích | `1a51e31` |
| 086 | [x] | G0 | Ghi kết quả ngày 13/12 và các mục còn mở | `commit này` |

## Kiểm tra

- Đã thực hiện bù 12/12 và làm 13/12 theo lịch 100 commit riêng của B. Mốc trước hai ngày là dd8e141. Sau mục 086, lịch đạt 86/100 về số commit. Phần nghiệm thu hiệu năng còn mở.
- Trong backend, Ruff check và format --check đạt (loại thư mục .pytest-tmp cũ bị Windows chặn). python scripts/generate_openapi.py --check đạt.
- Python 3.12.13, PostgreSQL 16 riêng và ffprobe thật. python -m pytest -p no:cacheprovider --basetemp <thư-mục-tạm> -q --tb=line cho 789 ca đạt, 4 bỏ qua do thiếu listener đồng thời IPv4 và IPv6, sched_setaffinity, /proc hoặc quyền symlink.
- Lượt đầy đủ bắt đầu sau mục 071. Đã chạy lại nhóm metrics, admission, observability, load và cấu hình ở 085 với 77 ca đạt, 3 bỏ qua. Nhóm release_load và privacy ở 083 có 12 ca đạt. Ca long_history ở 084 đạt trên database riêng khác. Các nhóm có giao nhau, không cộng số ca.
- Gitleaks 8.24.3 phát hiện và che mẫu tổng hợp. Quét git từ dd8e141 đến 1a51e31 không phát hiện secret. Chưa chạy GitHub Actions.
- [Số liệu và cách chạy Compose](../../docs/backend/measurements-2026-12-13/README.md). Đã tính lại p50 và p95 riêng từ CSV ở các lượt đối chứng. Bài thử 40 client đạt 3/4 lượt, 247 client đạt 0/4. Các stack dùng worker giả lập và chia sẻ tài nguyên máy. Chọn đối chứng 079, chưa đổi mặc định. Cần đo lặp trên máy rảnh.
- Ca ngắt DB và ca gửi lại qua proxy đều đạt. Xóa 100 cuộc họp mất 5,8623 giây, 2.007 câu SQL, không còn thư mục của chủ đã xóa. Số query là điểm cần rà soát tiếp.

Chưa push hoặc mở PR. CI và review của nhóm trưởng còn chờ.
