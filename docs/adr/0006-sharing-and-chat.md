# ADR 0006: Chia sẻ cuộc họp theo nhóm và chat

- **Trạng thái:** Chấp nhận (2026-12-23). Nhóm trưởng duyệt làm hai đợt, người nhận chỉ được xem.
- **Người đề xuất:** C.
- **Liên quan:** [thiết kế](../superpowers/specs/2026-12-23-sharing-groups-chat-design.md), [ADR 0004](0004-meeting-status-during-reruns.md) (khóa hàng cuộc họp).

## Bối cảnh

Chỉ chủ cuộc họp mở được cuộc họp. Người dùng muốn cho người khác xem, theo nhóm hoặc gửi riêng như Messenger. Backend kiểm quyền bằng phép so `owner_id` lặp lại 20 chỗ trong 11 file. API chạy nhiều process và chưa có kênh thời gian thực.

## Quyết định

1. **Quyền chỉ có hai mức:** chủ và người xem. Quyền tính lại ở mỗi request, tại một chỗ (`services/meetings/access.py`).
2. **Người xem làm việc của chủ thì nhận 403, người lạ nhận 404.** Trả 403 cho người lạ sẽ cho họ biết cuộc họp có tồn tại. Người xem thì đã biết, và 403 giúp giao diện báo đúng lý do.
3. **Người xem không nhận bản AI gốc và lịch sử sửa.** Chủ có thể đã sửa để bỏ bớt nội dung trước khi chia sẻ.
4. **Tin mới lấy bằng cách hỏi theo chu kỳ,** 3 giây ở khung chat đang mở và 15 giây ở danh sách.
5. **Mỗi tin có `seq` tăng dần trong hội thoại,** cấp khi đang khóa hàng hội thoại. Hỏi "các tin sau `seq` N" vì thế không sót tin.
6. **Thẻ cuộc họp không lưu tiêu đề.** Tiêu đề đọc theo quyền hiện tại, nên thu hồi là mất ngay cả trong tin cũ.

## Phương án đã cân nhắc

| Phương án | Vì sao không chọn |
|---|---|
| Link công khai | Ai có link cũng xem được nội dung họp |
| WebSocket hoặc SSE | Cần kênh chung giữa các process và cách giữ kết nối riêng ở nginx; tin đến nhanh hơn vài giây không đáng |
| Hỏi tin mới theo `created_at` | Hai giao dịch commit khác thứ tự thời gian thì client bỏ sót tin |
| Chống gửi trùng bằng `idempotency_keys` | Bảng đó giữ cả phản hồi, tức nội dung tin nhắn, thêm 28 ngày |

## Hệ quả

- **Được:** không thêm dịch vụ hay dependency; thu hồi có hiệu lực ngay ở request kế tiếp.
- **Mất:** mỗi khung chat đang mở gửi một request mỗi 3 giây, nên truy vấn đọc tin phải nhẹ và có test số truy vấn.
- **Giới hạn:** thu hồi không lấy lại được file người nhận đã xuất; chưa có chặn người; ai biết email cũng nhắn được.
- **Mọi API cuộc họp mới** phải khai quyền trong bảng của test PRIV-18, nếu không CI đỏ.
