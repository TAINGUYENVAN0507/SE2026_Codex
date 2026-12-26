# B · 26/12/2026 · FE-23

Theo yêu cầu cập nhật giao diện điện thoại, tiếp nối phần ghi âm trong [phân công trước](../2026-12-24/member-b.md).

- [x] `975d33f` Cho phép tạm dừng và tiếp tục ghi trên iOS, gửi mức âm về giao diện, cập nhật màn hình kết nối và các ca kiểm tra trên iPhone.
- [x] `17f5146` Áp dụng thiết kế Biên bản cho giao diện điện thoại, thêm chế độ tối và cập nhật các kiểm thử liên quan.
- [x] `0c5199d` Giới hạn nguồn nghe thử ở URL blob, kiểm tra thu hồi khi thay tệp và bổ sung kiểm thử giao diện điện thoại theo phản hồi CI của PR #153.
- [x] `fdb75ba` Chặn URL blob khác nguồn khi nghe thử, mã hóa định danh tệp và kiểm tra phát lại bằng micro ảo trên Chromium. Đạt 33 kiểm thử tạo cuộc họp và tải tệp sau thay đổi này.
- [x] `c645221` Giữ độ tương phản khi chuyển giao diện, sửa tên trợ năng của ảnh đại diện và nút gửi tin. Đạt 45 kiểm thử thành phần và chat. Kiểm tra lại bằng Chromium với hiệu ứng bật khi đổi chiều rộng từ 1280 xuống 375 px.
- [x] `5a20a78` Sửa tiêu đề đối chiếu công việc bị ẩn trên điện thoại. Kiểm tra lưu nháp sau xung đột trên Chromium ở 375 px, không mất người phụ trách. Đạt 220 kiểm thử biên bản và chi tiết cuộc họp.

## Kiểm tra

- `frontend/` đạt `npm run lint`, `npm run format:check -- --end-of-line auto`, `npm run typecheck`, `npm run build` và `npm run test:coverage -- --pool=threads` (669/669, 92,33% dòng và 85,38% nhánh). Vite cảnh báo kích thước gói JavaScript chính.
- `mobile/` đạt `npm test` (11/11). Các test này kiểm tra trang kết nối máy chủ.
- Đã mở giao diện trên Chromium với API mô phỏng, kiểm tra màn hình nhỏ, cỡ chữ lớn, chế độ tối và luồng ghi âm. Cần kiểm tra riêng bằng Xcode và micro iPhone theo [kịch bản iOS](../../mobile/e2e/ios-recording.md).
