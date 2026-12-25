# FE-23 · Kiểm tra ghi âm trên Android

Cài `mobile/bien-ban.apk` trên Android 8 trở lên. Kết nối tới máy chủ đang chạy giao diện web cùng phiên bản theo [hướng dẫn cài app](../../docs/mobile.md). Chỉ thử bằng giọng của mình và nội dung tự đặt. Không lưu bản ghi, thông tin đăng nhập hay dữ liệu cá nhân vào repo.

| Tình huống | Thao tác | Kết quả cần kiểm tra |
|---|---|---|
| Mạng nội bộ | Trên Android 17 trở lên, nhập IP riêng của máy chủ cùng Wi-Fi. Từ chối quyền mạng nội bộ rồi cấp lại và thử kết nối. | Khi từ chối, app hướng dẫn bật quyền và chưa lưu máy chủ. Sau khi cấp quyền, app mở trang đăng nhập. Với địa chỉ HTTPS công khai, app không hỏi quyền này. |
| Quyền ghi âm | Mở **Cuộc họp mới**, chọn ghi âm, xác nhận đồng ý. Lần lượt từ chối micro, tắt thông báo ứng dụng và tắt riêng kênh **Ghi âm**. | App nêu đúng quyền cần bật. Micro không chạy khi thiếu quyền. Sau khi bật lại, có thể bắt đầu ghi. |
| Khóa màn hình | Bắt đầu ghi, đọc một câu, chuyển sang ứng dụng khác, khóa màn hình rồi đọc một câu khác. Mở lại app và dừng. | Có thông báo khi ghi. Đồng hồ tính cả thời gian khóa màn hình. Nghe lại được cả hai câu. |
| Dừng từ thông báo | Trong lúc app ở nền, chọn **Dừng ghi âm** từ thông báo rồi trở lại app. | Micro và thông báo đều tắt. Có thể nghe lại bản ghi. Chỉ tải lên sau khi chọn **Tạo biên bản**. |
| Tạm dừng | Ghi một câu, chọn **Tạm dừng**, đọc một câu khác rồi chọn **Tiếp tục ghi**. Đọc câu cuối và dừng ghi. Lặp lại với thao tác dừng ngay lúc tạm dừng. | Đồng hồ trên trang không tính thời gian nghỉ. Thông báo hiện trạng thái tạm dừng. Khi nghe lại, không có câu ở giữa. |
| Giới hạn dung lượng | Dùng máy chủ thử nghiệm đặt `MAX_UPLOAD_MB=1` và giới hạn thời lượng đủ dài. Ghi đến khi app tự dừng. | App báo đã dừng vì dung lượng. Kiểm tra file nghe được và gửi thành công. Nếu file vẫn quá lớn, tăng giới hạn trên máy chủ, chọn **Cập nhật giới hạn** rồi **Thử lấy lại bản ghi**. |
| Tải lại giao diện | Trong bản Debug, tạm chặn việc đọc bản ghi sau khi dừng từ thông báo. Tải lại WebView ở trang tạo cuộc họp trong cùng tiến trình, cùng máy chủ và tài khoản. Lặp lại với tài khoản khác. | Chỉ đúng chủ phiên nhận được bản ghi chưa chuyển xong. Sau khi trang đã nhận file, tải lại lần nữa không được khôi phục. Đóng hẳn app thì không thể khôi phục. |
| Mất mạng khi gửi | Bấm **Tạo biên bản**, ngắt mạng lúc đang tải lên rồi kết nối lại trong 30 giây. Lặp lại với **Hủy tải lên** khi mất mạng. | Khi còn trên trang và cùng tài khoản, ứng dụng thử gửi lại tối đa một lần với cùng khóa chống trùng. Không tạo hai cuộc họp. Khi đã hủy thì không gửi tiếp. |
| Gián đoạn | Dùng cuộc gọi thử để hệ thống ngắt quyền thu âm của app. Quay lại sau cuộc gọi. | Khi phát hiện gián đoạn, app dừng, cảnh báo và giữ phần đã thu nếu hợp lệ. App không tự bật lại micro. |
| Giới hạn thời lượng | Đặt `MAX_DURATION_SEC=120` trên máy chủ thử nghiệm, bắt đầu ghi rồi khóa màn hình trên hai phút. | App tự dừng ngay trước giới hạn, đọc lại được bản ghi và máy chủ nhận file khi gửi. |
| Bỏ bản ghi | Khi đang ghi, bấm Quay lại rồi chọn **Ở lại**. Sau đó bỏ bản ghi và bắt đầu lần mới. | Chọn ở lại vẫn giữ bản ghi. Khi bỏ, thông báo cũ biến mất và không dừng lần ghi mới. |
| Tắt app | Vuốt app khỏi danh sách gần đây khi đang ghi rồi mở lại. | Micro và thông báo tắt. Bản ghi dở không xuất hiện lại và không được tải lên. |

Kịch bản Maestro trong `online.yaml` đã cấp sẵn quyền khi khởi chạy. Cần kiểm tra riêng việc từ chối quyền, khóa màn hình và cuộc gọi trên thiết bị.
