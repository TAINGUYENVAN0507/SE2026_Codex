# Sửa người phụ trách trong xung đột công việc — 08/12/2026

Theo yêu cầu sửa riêng sau khi PR #104 đã merge, trên main `6b99319`; không tạo phân công hoặc thay bảng kết quả ngày 07/12. [Nhận xét của Quang](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/104#discussion_r4827577329).

## Lỗi và cách sửa

Công việc version 1 chưa giao, tab khác gán speaker ID lên version 2 nhưng assignee_name vẫn null. Đối chiếu trước đây ghi “Chưa giao”, rồi lưu toàn bộ nháp cũ có thể xóa phân công vừa được gán.

Snapshot nay giữ speaker ID. Tên ưu tiên tên tự nhập, sau đó tên người nói trong transcript; có ID nhưng chưa có tên thì ghi rõ đã được gán. Áp dụng cho bản hiện tại, nháp, danh sách và nháp công việc cũ. Payload thiếu trường speaker ID đọc lại danh sách thay vì đoán null.

Xem bản mới không đổi version/nháp hoặc gửi PATCH. Khi xác nhận Tiếp tục với bản nháp, nếu cặp tên/ID vẫn giống lúc mở editor thì nhận phân công hiện tại; nếu cặp đó đã khác thì giữ lựa chọn trong nháp, bao gồm bỏ phân công. Nội dung nháp luôn giữ và vẫn phải bấm Lưu riêng. Nếu có thay đổi ở nơi khác sau khi xem, API vẫn có thể trả 409 lần nữa.

## Bằng chứng

- TaskAssigneeConflict: 7 ca đỏ trước sửa; sau sửa cùng các test xung đột/tải lại/F5: 19 passed/4 file. Kiểm cả current đầy đủ và metadata tối thiểu, xem đúng người được gán, giữ phân công chưa sửa, giữ tên tự nhập, giữ bỏ phân công chủ động và nhãn ID chưa có tên. Kiểm canary không hiện và không PATCH khi đọc/xác nhận.
- E2E mới two-tab-task-assignee: API/PostgreSQL 16 thật, hai browserContext cùng owner; tab 1 gán speaker ID với tên null, tab 2 giữ nháp nội dung qua 409, đối chiếu đúng tên và lưu version 3. Reload và GET vẫn có speaker ID, tên null. Không chặn response API.
- Lượt E2E đầu: ca mới bị axe heading-order, hai ca hồi quy cũ đạt. Đã sửa cấp heading theo ngữ cảnh, không tắt rule. Lượt cuối **3 passed, 0 failed/flaky/skipped**, retries=0, 138,48 giây Playwright (139,11 giây cả lệnh): ca mới + hai luồng hai tab task/summary cũ.
- Axe desktop 1280px/mobile 375px không violation; đã xem hai ảnh mới, tên người phụ trách đọc được và không tràn ngang. Detector trả []. Không thay CSS, màu hoặc font.
- Toàn frontend: **443 passed/74 file, 0 skipped**. Coverage lines **89,95%**, branches **85,70%**; giữ ngưỡng 88/84 và include/exclude. Lint, format, typecheck, build và gen:api đạt; schema không drift.
- Owner/meeting/context/storage/container thử đã dọn; tập tên thư mục appdata 144/155 không đổi, không phải kiểm hash toàn bộ byte dữ liệu.

[Bằng chứng máy đọc được](../evidence/final/frontend-task-assignee-fix-2026-12-08.json). Log/ảnh UTF-8 ở SE-local/se-day25 ngoài repo. Pipeline fake chỉ kiểm luồng, không chứng minh chất lượng AI; chưa kiểm screen reader vật lý. Bản sửa hiện chỉ ở local, chưa push/mở PR mới hoặc đăng phản hồi review GitHub.
