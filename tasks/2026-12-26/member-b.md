# B · 26/12/2026 · FE-23

Theo yêu cầu cập nhật giao diện điện thoại, tiếp nối phần ghi âm trong [phân công trước](../2026-12-24/member-b.md).

- [x] `975d33f` Cho phép tạm dừng và tiếp tục ghi trên iOS, gửi mức âm về giao diện, cập nhật màn hình kết nối và các ca kiểm tra trên iPhone.
- [x] `17f5146` Áp dụng thiết kế Biên bản cho giao diện điện thoại, thêm chế độ tối và cập nhật các kiểm thử liên quan.

## Kiểm tra

- `frontend/` đạt `npm run lint`, `npm run format:check -- --end-of-line auto`, `npm run typecheck`, `npm run build` và `npm test` (663/663). Vite cảnh báo kích thước gói JavaScript chính.
- `mobile/` đạt `npm test` (11/11). Các test này kiểm tra trang kết nối máy chủ.
- Đã mở giao diện trên Chromium với API mô phỏng, kiểm tra màn hình nhỏ, cỡ chữ lớn, chế độ tối và luồng ghi âm. Cần kiểm tra riêng bằng Xcode và micro iPhone theo [kịch bản iOS](../../mobile/e2e/ios-recording.md).
