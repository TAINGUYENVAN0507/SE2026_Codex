# 2026-12-24 · Member B: máy chủ cho app điện thoại (Đợt 26)

- **Người làm:** B (`@minhquangha`), nhánh `haquang`.
- **Hạn:** 25/12, 12:00. Trễ thì báo C ngay.
- **Đọc trước:** [`docs/mobile.md`](../../docs/mobile.md), [ADR 0007](../../docs/adr/0007-phone-app.md).
- **Điều kiện bắt đầu:** PR #142 đã vào `main`.

## 1. [ ] Thử nối điện thoại vào máy chủ trong mạng nội bộ (FE-23)

- **Việc:** chạy `scripts/demo_local.sh start --lan` trên máy mình, rồi mở app (hoặc trình duyệt điện thoại) theo ba cách: Wi-Fi ở nhà, Wi-Fi trường, điểm phát sóng của điện thoại.
- **Xong khi:** mục 4 của `docs/mobile.md` ghi rõ cách nào chạy được và lệnh mở tường lửa đã dùng. Kiểm thêm: từ điện thoại mở `http://<IP>:8000` phải **không** vào được, vì API chỉ nghe ở 127.0.0.1.
- **Message:** `docs(mobile): record which networks let the phone reach the server (FE-23)`

## 2. [x] Giữ đăng nhập khi app bị tắt (FE-23)

- **Kết quả 25/12:** C làm thay để kịp hạn, commit `84cfbc0`. Test trên máy ảo đòi app mở lại vào thẳng danh sách cuộc họp.

- **Hiện trạng:** cookie phiên ở `backend/app/api/v1/auth.py` không có `max_age`, nên điện thoại xóa nó khi app bị tắt hẳn và người dùng phải đăng nhập lại.
- **Việc:** đặt `max_age` bằng thời hạn của JWT ở mọi chỗ đặt cookie (đăng nhập, đăng ký). Đăng xuất vẫn xóa cookie ngay.
- **Xong khi:** test kiểm `Max-Age` bằng đúng thời hạn token; `HttpOnly`, `SameSite=Lax` và `Secure` ở production giữ nguyên (đã có test trong `tests/api/test_auth.py`). Xóa dòng giới hạn tương ứng ở mục 7 của `docs/mobile.md`.
- **Message:** `feat(backend): keep the session cookie until the token expires (FE-23)`

## 3. [x] Đọc lại phần bảo mật của app (FE-23)

- **Kết quả 25/12 (C đọc thay):** quy tắc địa chỉ: không có địa chỉ ngoài mạng nội bộ nào được nhận qua `http`. Chính sách dữ liệu thiếu cookie phiên trên điện thoại, đã thêm ở mục 2.

- **Việc:** xem `mobile/server-address-cases.tsv`, `ServerAddress.java`, `ServerAddress.swift` và mục 2 của `docs/privacy/data-policy.md`. Tìm địa chỉ nào ngoài mạng nội bộ mà vẫn được nhận qua `http`, hoặc dữ liệu cuộc họp nào còn lại trên điện thoại mà chính sách chưa ghi.
- **Xong khi:** mỗi chỗ thiếu là một dòng mới trong bảng ca test hoặc trong chính sách. Không thấy gì thì ghi "không có" vào file này.
- **Message:** `test(mobile): cover more server addresses (FE-23)`

## 4. Bổ sung ngày 25/12 theo yêu cầu mở rộng ghi âm cho cả Android và iOS (FE-23)

- [x] `7873045` Bảo vệ bản ghi chưa gửi trên giao diện chung, cho thử đọc lại và dùng giới hạn từ máy chủ.
- [x] `5693651` Cập nhật bộ ghi iOS để xử lý gián đoạn và chuyển việc đọc file sang hàng đợi nền.
- [x] `af016f4` Cập nhật dịch vụ ghi âm Android, nút dừng trên thông báo và quyền mạng nội bộ. Đã build APK và xác minh chữ ký bản debug.
- [x] `2a4912b` Giới hạn dung lượng, hỗ trợ tạm dừng, tiếp tục và hiển thị thời gian thực ghi. Chỉ khôi phục bản chưa nhận trong cùng tác vụ Android, tài khoản và máy chủ.
- [x] `f7ab7ea` Đọc file theo khối, giữ bản tạm khi trang từ chối file và thử gửi lại một lần sau khi mất mạng nếu tài khoản vẫn khớp.
- [x] `b6cf8aa` Xác minh tài khoản trước mỗi lần tự gửi lại sau lỗi 503 hoặc mất mạng. Dừng nếu tài khoản đổi hoặc không xác minh được.
- [x] `5f5cd6b` Bỏ qua phản hồi cũ từ phiên trước và cho phép ghi mới khi bản tạm hết hạn. Đã chạy 654 test frontend và kiểm tra lại ba lỗi trên Chromium với API và cầu nối Android giả lập.

Chưa chạy Xcode hoặc thử trên điện thoại thật. Các kiểm tra tự động không thay thế việc thử ba mạng ở mục 1.
