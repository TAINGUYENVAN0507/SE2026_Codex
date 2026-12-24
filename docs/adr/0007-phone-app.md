# ADR 0007: App điện thoại bằng Capacitor, mở giao diện web của máy chủ

- **Ngày:** 2026-12-24
- **Trạng thái:** đã duyệt (nhóm trưởng)
- **Task:** FE-23

## Bối cảnh

Đề yêu cầu có cả web và app, cả Android và iOS. Hạn nộp 26/12. Giao diện web đã đủ chức năng và dùng được trên màn hình nhỏ. Đăng nhập dùng cookie HttpOnly, `SameSite=Lax`.

## Các phương án

| Phương án | Được | Mất |
|---|---|---|
| Viết lại bằng React Native hoặc Flutter | Giao diện gốc của từng hệ | Làm lại 11 trang và test; không kịp hạn |
| Capacitor, đóng gói sẵn bản build của web vào app | Mở được khi mất mạng | Khác origin với API: phải đổi cookie, CORS và mọi địa chỉ API; web và app dễ lệch phiên bản |
| **Capacitor, mở trang web của máy chủ** | Backend không đổi; sửa web là app có ngay; đăng nhập, tải lên, nghe lại đi cùng một đường đã test | Cần kết nối máy chủ mới dùng được |
| PWA (thêm vào màn hình chính) | Không cần cài | Không phải app; iOS dừng ghi âm khi tắt màn hình |

## Quyết định

Chọn phương án mở trang web của máy chủ, vì mọi chức năng đều cần máy chủ nên bản đóng gói sẵn cũng không dùng được khi mất mạng.

Phần viết riêng bằng Java và Swift chỉ gồm việc mà trang web không làm được: ghi âm khi tắt màn hình, nhớ địa chỉ máy chủ, trang báo mất kết nối. Lưu file dùng plugin chính thức Filesystem và Share.

## Hệ quả

- Trang web của máy chủ gọi được plugin của app, nên chỉ nhận máy chủ người dùng tự nhập: `https`, hoặc `http` trong mạng nội bộ. Quy tắc này có ở ba nơi (trang kết nối, Java, Swift) và dùng chung bảng ca test `mobile/server-address-cases.tsv`.
- Android phải cho phép `http` ở mức cả app, vì cấu hình mạng của Android không nhận dải IP; quy tắc trên là chỗ chặn `http` ra Internet.
- Web phải chạy được khi không có HTTPS: không dùng thẳng `crypto.randomUUID`, dùng `randomId()`.
- Máy chủ và app phát hành riêng: đổi phương thức của plugin `MeetingApp` thì phải giữ tương thích với app đã cài.
