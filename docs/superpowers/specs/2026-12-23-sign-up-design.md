# Thiết kế: tự đăng ký tài khoản trên web

Ngày 2026-12-23. Người duyệt: nhóm trưởng (member C).

## Mục đích

Web chưa có cách tạo tài khoản; chỉ tạo được bằng lệnh trên máy chủ. Người dùng cần tự đăng ký rồi dùng ngay bằng chính tài khoản đó.

## Mục tiêu, không làm, không được xảy ra

- Mục tiêu:
  - Trang đăng nhập có link "Tạo tài khoản". Form gồm tên hiển thị, email, mật khẩu, nhập lại mật khẩu.
  - Đăng ký xong vào thẳng danh sách cuộc họp; lần sau đăng nhập bằng tài khoản đó.
  - Có công tắc tắt đăng ký, mặc định bật.
- Không làm: email xác nhận, quên mật khẩu, mã mời, đăng nhập Google.
- Không được xảy ra:
  - Hai tài khoản cùng email, kể cả khi khác chữ hoa hay gửi cùng lúc.
  - Mật khẩu xuất hiện trong log hoặc trong phản hồi lỗi.
  - Tài khoản tạo bằng lệnh trước đây không đăng nhập được nữa.

## Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| Mở tự do, có công tắc tắt | Ai có link cũng đăng ký được; link demo đổi mỗi lần mở và chỉ sống khi máy bật | **Chọn** |
| Bắt nhập mã mời | An toàn hơn, thêm một bước cho người dùng | Không chọn |

## Thiết kế

- `POST /api/v1/auth/register` nhận `email`, `display_name`, `password`; trả 201 cùng thông tin người dùng và đặt cookie phiên giống đăng nhập.
- Tên 1–100 ký tự và email tối đa 255 ký tự, đều cắt khoảng trắng hai đầu. Email lưu chữ thường. Mật khẩu 8–128 ký tự, giữ nguyên từng ký tự.
- Email đã có (không phân biệt hoa thường): 409 `EMAIL_ALREADY_REGISTERED`. Hai yêu cầu cùng lúc: ràng buộc unique của DB quyết định, yêu cầu sau cũng nhận 409.
- `ALLOW_REGISTRATION=false`: trả 403 `REGISTRATION_DISABLED`; `GET /config` báo `registration_enabled` để web ẩn link.
- Đăng nhập tìm đúng email đã gõ trước, không có thì tìm dạng chữ thường. Nhờ vậy tài khoản cũ có chữ hoa vẫn vào được.
- Lỗi validation của `/auth/*` không trả lại giá trị đã nhập.
- Web: trang `/register` dùng chung khung với trang đăng nhập, giữ `next` khi chuyển qua lại.

## Để người làm tự quyết

Tên component, cách chia file CSS, câu chữ phụ.
