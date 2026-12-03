# ADR 0004: Trạng thái cuộc họp trong lúc chạy lại

- **Trạng thái:** Đề xuất (2026-12-02). Chờ nhóm trưởng review.
- **Người đề xuất:** B.
- **Task:** AD-018, BE-10, BE-16.

## Bối cảnh

Ở Đợt 19, lỗi trước #90 làm cuộc họp `ready`/`partial` chuyển sang `failed` ngay khi nhận job chạy lại. Nếu job lỗi trước khi ghi transcript mới, transcript cũ vẫn còn trong cơ sở dữ liệu nhưng UI ẩn kết quả. Hai điểm chặn trong review #90 liên quan tới việc khóa các chỉnh sửa đang chạy lại và dấu nội dung của upload. Ngày 2026-12-02, kiểm thử hồi quy bổ sung phát hiện job chạy lại toàn bộ cuộc họp `partial` vẫn làm `GET /summary` báo `failed` trong khi job đang chờ.

## Quyết định

- Cuộc họp đã có kết quả giữ `ready` hoặc `partial` khi nhận job chạy lại. Worker chỉ cập nhật trạng thái cuối khi job kết thúc; lỗi trước khi ghi transcript mới không làm mất trạng thái và transcript cũ.
- Summary trả `pending` khi cuộc họp có bất kỳ job `queued`, `running` hoặc `retry_scheduled` nào. Job từ đầu pipeline hay từ `summarize` đều kết thúc bằng bước summary.
- Thao tác sửa segment hoặc speaker và thao tác nhận job chạy lại khóa cùng hàng meeting bằng `SELECT ... FOR UPDATE`. Chỉ một phía được đi qua kiểm tra và commit tại một thời điểm. Nếu sửa transcript được commit trước, job chạy lại từ pipeline trả `HAS_USER_EDITS`; nếu job ghi transcript được nhận trước, chỉnh sửa trả `JOB_ALREADY_ACTIVE`.
- Thay đổi được bao phủ bởi [test trạng thái summary khi chạy lại](../../backend/tests/integration/test_rerun_in_progress_postgres.py), [test khóa giữa sửa và chạy lại](../../backend/tests/integration/test_rerun_in_progress_postgres.py), và các test kiểm tra lỗi của [test mã lỗi](../../backend/tests/contract/test_error_codes.py).

## Phương án đã cân nhắc

| Phương án | Hệ quả |
|---|---|
| Chuyển mọi meeting sang `processing` khi nhận job | Ẩn kết quả cũ khi retry thất bại sớm; buộc UI xử lý thêm trạng thái trung gian và không phản ánh dữ liệu còn đọc được. |
| Chỉ báo summary `pending` cho job có `from_stage=summarize` | Job chạy lại toàn bộ hoặc từ ASR vẫn có thể tạo summary, nhưng UI hiển thị `failed` và cho bấm một thao tác đang bị 409 từ chối. |
| Chỉ kiểm tra trạng thái job mà không khóa meeting | Request sửa và request chạy lại có thể cùng qua kiểm tra; worker có thể ghi đè chỉnh sửa vừa commit. |

## Hệ quả

- UI có thể tiếp tục hiển thị kết quả đã có trong lúc chạy lại, đồng thời biết summary đang chờ.
- Khóa hàng meeting tuần tự hóa các thao tác sửa transcript/người nói với việc nhận job chạy lại; request đến sau có thể phải đợi transaction trước.
- Job từ pipeline không thể bắt đầu nếu đã có chỉnh sửa transcript do người dùng, trừ job chỉ tạo lại summary.
