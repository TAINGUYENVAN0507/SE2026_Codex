# FE-23 · Kiểm tra ghi âm trên iPhone

Dùng bản iOS và giao diện web đã cập nhật. Chỉ thu giọng của mình với nội dung tự đặt. Không đưa âm thanh hoặc thông tin tài khoản vào kết quả kiểm thử.

| Tình huống | Thao tác | Kết quả cần kiểm tra |
|---|---|---|
| Tạm dừng và tiếp tục | Ghi một câu, bấm **Tạm dừng**, chờ vài giây rồi bấm **Tiếp tục** và ghi câu thứ hai. Chọn **Kết thúc** để nghe lại. | Mức âm thay đổi khi nói, đồng hồ dừng trong lúc nghỉ. File nghe được cả hai câu và không có khoảng nghỉ đã loại bỏ. |
| Hủy trong lúc ghi | Bấm **Hủy**, sau đó **Giữ bản ghi**. Bấm **Hủy** lần nữa và chọn **Xóa bản ghi**. | Lần đầu vẫn giữ phiên ghi. Lần sau micro dừng và bản đang ghi bị bỏ, không tải lên máy chủ. |
| Cuộc gọi đến | Đang ghi thì nhận cuộc gọi. Kết thúc cuộc gọi, đọc thêm một câu rồi dừng ghi. | Nếu thu tiếp được, nghe thấy câu vừa đọc. Nếu thu tiếp thất bại, đồng hồ ngừng chạy và app cảnh báo gián đoạn. Phần trước cuộc gọi còn nghe được nếu file hợp lệ. |
| Lỗi khởi tạo bộ ghi | Trong bản Debug cục bộ, dùng URL thuộc thư mục không tồn tại khi tạo `AVAudioRecorder` để gây lỗi sau khi kích hoạt phiên âm thanh. | App báo lỗi, chạy qua `close()` và không giữ phiên âm thanh. Khôi phục URL bình thường rồi kiểm tra ghi mới. |
| Lỗi đọc bản ghi | Trong bản Debug, mô phỏng lỗi đọc một lần ở `readRecording` sau khi dừng ghi. Chọn **Thử lấy lại bản ghi**. | Nghe lại được file mà không phải thu lại. Chưa có yêu cầu tải lên. |
| Đổi tài khoản | Lặp lại lỗi đọc, đăng xuất thay vì thử lại. Đăng nhập bằng tài khoản thử nghiệm khác và mở **Cuộc họp mới**. | Không có tên hoặc nội dung bản ghi trước. |
| Chia sẻ | Xuất biên bản và đóng bảng chia sẻ. Lặp lại với lỗi mở bảng chia sẻ ở bản Debug. | Khi chủ động đóng thì không có cảnh báo. Khi mở thất bại thì có thông báo và có thể thử lại. |
| Rời trang | Khi đang ghi, thử quay lại, chuyển sang Nhóm hoặc đăng xuất. Chọn **Ở lại**. Dừng ghi và lặp lại trước khi gửi. | Micro tiếp tục chạy nếu đang ghi. Nếu đã dừng thì vẫn nghe thử được. Chọn **Bỏ bản ghi** mới rời trang. |
| Giới hạn thời lượng | Dùng máy chủ thử nghiệm đặt `MAX_DURATION_SEC=120`. Ghi đến khi app tự dừng, có khóa màn hình ở giữa. | App hiện tối đa 2 phút và dừng sớm một chút để tránh vượt giới hạn khi mã hóa. File gửi được sau khi bấm **Tạo biên bản**. |
| Bản ghi dài | Dùng Instruments theo dõi luồng chính và bộ nhớ khi dừng, đọc, tải lên và nghe lại nhiều bản ghi. | Đọc và mã hóa Base64 chạy trên hàng đợi nền. Trang chi tiết phát audio từ máy chủ. Kiểm tra bộ nhớ sau khi rời từng cuộc họp. |
| Đổi máy chủ | Chọn **Đổi máy chủ** ngay tại trang đăng nhập. | App mở trang nhập địa chỉ. Trình duyệt thường không hiện nút này. |

Các ca trên cần kiểm tra riêng. Kịch bản Maestro trong `online.yaml` chỉ chuyển app về nền trong lúc ghi, không mô phỏng cuộc gọi.
