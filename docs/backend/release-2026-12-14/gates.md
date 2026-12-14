# Kiểm tra ứng viên ngày 14/12/2026

Mốc ứng viên cho API, frontend và bộ test là `fcee697c74dc184b07d6b8ee56dd5a7102a9459e`.
Các commit tiếp theo chỉ bổ sung công cụ nghiệm thu, số đo và tài liệu.
Danh sách commit nằm ở [phân công B](../../../tasks/2026-12-14/member-b.md).

## Kết quả

| Kiểm tra | Kết quả quan sát |
|---|---|
| Linux, Python 3.12.16, PostgreSQL 16.15, ffprobe 5.1.9 | 794 đạt, 0 lỗi, 1 bỏ qua trong 380,41 giây. JUnit lưu cục bộ. |
| Kiểm tra IPv4 và IPv6 riêng | 1 đạt trong 0,12 giây với PostgreSQL cùng không gian mạng. |
| Ruff 0.17.1 | Lint đạt, 210 tệp đúng định dạng theo quy tắc loại trừ của repo. |
| OpenAPI | Khớp `contracts/openapi.json`. |
| Frontend trên Windows, Node 24.18.0 | `npm run typecheck` và bản build Vite đạt. |
| Hai bộ test tải trên Windows, Python 3.12.13 | 45 đạt, 3 bỏ qua do thiếu sched_setaffinity, /proc và quyền tạo symlink. Đây là một tập con của pytest. |

## Cách chạy lại

Dùng bản checkout sạch, PostgreSQL 16 **riêng cho test** và ffmpeg có ffprobe.
Đặt `DATABASE_URL` trỏ đến DB trống, cấp `JWT_SECRET` ngẫu nhiên ít nhất 32 byte,
bỏ `PROMETHEUS_MULTIPROC_DIR` khi chạy đơn tiến trình. Từ `backend/` chạy

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run python scripts/generate_openapi.py --check
uv run python -m pytest -q --tb=line --junitxml=/tmp/rc.xml
uv run python -m scripts.release_migrations
```

Lần đo dùng Git archive trên image Linux, chạy các lệnh trong môi trường
ảo sau khi đồng bộ. Đã bổ sung tài liệu và tệp kiểm tra liên kết từ cùng SHA
vào container trong lúc chạy, trước nhóm test tài liệu. Khi chạy bằng archive
cần giữ ngữ cảnh repo để Ruff đọc `.gitignore` (quy tắc `models/`).
Lần thử thiếu ngữ cảnh này báo 29 lỗi lint trong thư mục model.
Lượt pytest đầu với khóa mặc định của môi trường thử dài 31 byte và bộ tệp
chưa đầy đủ có 75 thất bại, 118 lỗi, 601 đạt và 1 bỏ qua. Lượt chính dùng
khóa tạm và DB mới. Không thay đổi cấu hình ứng dụng trong repo.

Ca `tests/unit/test_db_fixture.py::test_preflight_matches_ipv4_and_ipv6_on_real_postgres`
cần listener ở cả hai địa chỉ loopback. Lượt chính dùng DB qua tên dịch vụ Docker.
Đã chạy lại đúng node pytest trên cùng container Linux, với PostgreSQL tạm khác
dùng chung không gian mạng và lắng nghe localhost. Không cộng dồn hai lượt.

Lệnh migration cần quyền tạo DB thử. Công cụ tạo hai DB có tên ngẫu nhiên,
nạp meeting, bản AI, tóm tắt đã sửa và lịch sử ở revision 0007 rồi sao chép.
Bản sao lên head 0010, ghi tiêu đề, hạ về 0007 và kiểm tra dữ liệu. Ca này
đạt trên Windows kết nối PostgreSQL 16.15. Chưa thử hạ cấp dữ liệu phát sinh
riêng từ các bảng mới.

Trong `frontend/` dùng dependency đã cài, chạy `npm run typecheck` và
`node_modules/.bin/vite build --outDir ../reports/web14`. Đây là kiểm tra cục bộ.
Chưa chạy GitHub Actions hay xác nhận review của A và C.
