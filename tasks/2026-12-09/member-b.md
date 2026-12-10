# 2026-12-09 · Member B · Upload và cấu hình API

- **Nhánh** `haquang` · **Mốc đầu ngày** `8fbc125`
- **Kế hoạch** 14 commit, mục 015–028 của lịch 100 commit backend.

| STT | Xong | Task ID | Việc | Commit |
|---:|:---:|---|---|---|
| 015 | [x] | BE-02, BE-04 | Công bố giới hạn upload đang áp dụng | `b7f7da0` |
| 016 | [x] | BE-04 | Từ chối audio quá dài trước khi tạo job | `07a4c02` |
| 017 | [x] | BE-04 | Xử lý metadata chưa xác định thời lượng | `fd99cb3` |
| 018 | [x] | BE-04 | Từ chối thời lượng âm, NaN và vô cực | `fe5dbfb` |
| 019 | [x] | BE-04 | Dừng băm khi upload vượt giới hạn dung lượng | `633f62e` |
| 020 | [x] | BE-04, BE-12 | Truyền probe từ router vào service upload | `7316f70` |
| 021 | [x] | BE-04, BE-18 | Lưu dấu xử lý khi dọn upload thất bại | `aa88291` |
| 022 | [ ] | BE-02 | Công bố khả năng tóm tắt của worker qua cấu hình triển khai | `86903fe`, chờ A/C xác nhận cách đặt cờ khi triển khai |
| 023 | [x] | BE-02, BE-16 | Đối chiếu cấu hình và phản hồi upload qua Nginx | `33a9331` |
| 024 | [x] | BE-04, BE-17 | Kiểm tra replay sau khi đổi giới hạn | `fb7bbfa` |
| 025 | [x] | BE-04 | Kiểm tra ngưỡng thời lượng bằng ffprobe thật | `4870d64` |
| 026 | [ ] | BE-02, BE-04 | Ghi hợp đồng từ chối upload và retry | `20e6568`, chờ A đối chiếu fixture và hành vi frontend |
| 027 | [x] | BE-04, BE-16 | Kiểm tra 503 tại admission không để lại dữ liệu dở dang | `e281e1f` |
| 028 | [x] | G0 | Ghi kết quả ngày 09/12 | commit này |

## Kiểm tra

- `python -m pytest -q tests/api/test_upload_meeting.py tests/api/test_upload_idempotency_rt07.py tests/integration/test_ffprobe_real.py tests/contract` đạt 87 ca với PostgreSQL 16 và ffprobe thật.
- Ruff lint, Ruff format và `python scripts/generate_openapi.py --check` đều đạt.
- `python backend/scripts/smoke_compose.py --base-url <URL_NGINX> --check-upload-config 7 90 --skip-docker-logs` chạy qua Nginx và API trong container riêng. `GET /config` trả 7 MiB, 90 giây và upload lớn hơn 7 MiB một byte trả JSON HTTP 413 `FILE_TOO_LARGE`. Tài khoản tổng hợp được xóa sau kiểm thử.
- PR từ `haquang` vào `main` để A đối chiếu giới hạn và mã lỗi upload, C kiểm cấu hình worker.
