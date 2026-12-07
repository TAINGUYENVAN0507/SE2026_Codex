# Demo hai tab sửa công việc và tóm tắt — 07/12/2026

Dùng cuộc họp thử có trạng thái ready trên API thật, không dùng `/meetings/sprint-42` hoặc MSW. Chỉ dùng audio/nội dung tổng hợp hoặc dữ liệu đã có consent. Mở hai cửa sổ với profile khác nhau (hoặc thường và riêng tư), đăng nhập cùng tài khoản; tương ứng hai browserContext độc lập trong E2E.

## Công việc

1. Cả hai cửa sổ mở cùng cuộc họp, chọn Công việc và bấm Sửa cùng một dòng ở version 1. Nhập nội dung khác nhau; chưa lưu ở cửa sổ 2.
2. Cửa sổ 1 bấm Lưu công việc, nhận 200/version 2.
3. Cửa sổ 2 bấm Lưu công việc: nhận 409, giữ chữ trong form. Hộp “Công việc đã thay đổi” nhận focus ở nút đầu tiên. Nếu bấm Để sau, focus trở về Lưu công việc, version nháp vẫn là 1.
4. Mở lại xung đột. Nếu response có đủ `details.current`, xem mô tả/người phụ trách/hạn cạnh nháp ngay trong hộp. API hiện tại chỉ trả id/version thì bấm Tải lại danh sách công việc: xem bản hiện tại và bản nháp trong trang, không F5.
5. Chỉ đọc lại chưa cho phép ghi đè. Bấm Tiếp tục với bản nháp để xác nhận version 2, rồi bấm Lưu công việc riêng; nhận 200/version 3. Nếu một người khác tiếp tục sửa trong khoảng này, API vẫn có thể trả 409 lần nữa.
6. Tải lại trang: thấy đúng nội dung cửa sổ 2, GET trả version 3. Không áp nháp lên id mới nếu công việc cũ đã bị thay.

## Tóm tắt

1. Cả hai cửa sổ chọn Tóm tắt, bấm Chỉnh sửa cùng version 1 và nhập hai nội dung khác nhau.
2. Cửa sổ 1 bấm Lưu thành version 2. Cửa sổ 2 bấm Lưu: 409, giữ overview/ý chính/quyết định đang sửa.
3. Bấm Xem bản mới: đọc GET riêng và thấy bản của cửa sổ 1, không tự PUT. Lỗi đọc vẫn giữ nháp và cho đọc lại.
4. Đối chiếu rồi bấm Tiếp tục với bản nháp; sau đó bấm Lưu riêng thành version 3. Tải lại trang vẫn thấy bản của cửa sổ 2.
5. Để sau giữ nháp/version cũ, trả focus về Lưu; bấm Lưu lần nữa vẫn có thể nhận 409.

## Thử F5 và bàn phím

Khi nháp đã khác nội dung lúc mở form và hộp 409 đang hiện, thử tải lại trang. Trình duyệt hỏi rời trang; chọn ở lại giữ nguyên nháp. Sau khi lưu thành công hoặc Hủy, thử tải lại không còn cảnh báo từ nháp đó. Nếu đồng ý rời tài liệu thì nháp chưa lưu mất: cảnh báo không phải autosave. Việc rời trang qua React Router, tắt ứng dụng trên điện thoại hoặc trình duyệt không cho hiện prompt nằm ngoài bảo đảm của beforeunload.

Dùng Tab/Shift+Tab trong hộp, kiểm focus không ra nền; Để sau trả về nút đã mở hộp. Kiểm tự động đã xác nhận vào nút đầu/ra về Lưu, axe desktop 1280px và mobile 375px không có violation. Chưa thay thế kiểm screen reader vật lý. Trên mobile, phần đối chiếu công việc nằm trong vùng cuộn nội dung; cuộn lên để xem bản hiện tại và xuống để xem nháp/nút tiếp tục.

## Lệnh và số đo thật

Chạy trong frontend với PostgreSQL/database E2E riêng, `E2E_DATABASE_URL` và `SEED_DEMO_PASSWORD` đã cấu hình theo [FE-17](FE-17.md). Không đưa secret vào lệnh hoặc tài liệu.

```powershell
$env:FAKE_SCENARIO = 'slow'
npx.cmd playwright test e2e/flows/two-tab-task.spec.ts e2e/flows/two-tab-summary.spec.ts --retries=0
```

Mỗi test tự tạo owner tổng hợp, upload WAV 30 giây và xóa dữ liệu trong finally. Stack thật chạy API/PostgreSQL 16; worker dùng pipeline fake để kiểm luồng. Hai context cùng owner, không chặn response API. Lưu ở đây là thao tác nối tiếp có chủ đích tạo version cũ; không phải benchmark ghi đồng thời hoặc đánh giá chất lượng AI.

| Phép kiểm | Kết quả | Thời gian |
|---|---|---|
| Công việc, lượt đầu | 1 passed, 0 skipped/retry | 41,44 giây cho lệnh |
| Tóm tắt, lượt đầu | 1 passed, 0 skipped/retry | 36,28 giây cho lệnh |
| Axe/focus cả hai luồng | 2 passed; 4 trạng thái, 0 violation | 73,96 giây cho lệnh |
| Native beforeunload trong 409, cả hai luồng | 2 passed, giữ nháp khi chọn ở lại | 84,23 giây Playwright |

Các phép đo trên gồm upload/chờ worker/đăng nhập/thao tác UI, không coi là thời gian người dùng phải chờ khi chỉ lưu văn bản. Nhận xét UI của người dùng thực chưa được đo.

Mười vòng lặp: **20 passed, 0 failed/flaky/skipped**, retries=0; mỗi vòng một database mới, tổng 901.05 giây kể cả dựng/dọn stack. Hai spec mỗi spec 10/10. [Kết quả từng vòng](../evidence/final/frontend-two-tab-repeat-2026-12-07.json).

Bằng chứng: [công việc](../evidence/final/frontend-two-tab-task-2026-12-07.json), [tóm tắt](../evidence/final/frontend-two-tab-summary-2026-12-07.json), [axe/focus](../evidence/final/frontend-two-tab-accessibility-2026-12-07.json), [F5](../evidence/final/frontend-unsaved-draft-2026-12-07.json). Chi tiết hành vi: [FE-12](FE-12.md), [FE-16](FE-16.md). Log và ảnh tổng hợp giữ ngoài repo ở SE-local/se-day24; dữ liệu QA/storage/container đã dọn theo từng lượt, tập tên thư mục appdata phát triển 144/155 không đổi.
