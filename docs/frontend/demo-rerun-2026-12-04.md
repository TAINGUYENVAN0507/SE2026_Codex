# Demo chỉnh sửa và chạy lại — đợt 04/12, thực hiện 05/12/2026

Dùng tài khoản/WAV tổng hợp, PostgreSQL E2E riêng theo frontend/README.md. Đặt E2E_DATABASE_URL có tên database e2e, SEED_DEMO_PASSWORD ngẫu nhiên trong môi trường và FAKE_SCENARIO=slow. Không ghi mật khẩu vào lệnh, không đặt E2E_MANUAL_WORKER. Chạy từ frontend; các lệnh dùng retries=0, không chạy đồng thời vì chung cổng.

## 1. Danh sách thông báo kết thúc chạy lại

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/meeting-list-rerun.spec.ts --retries=0
```

Upload đến ready; spec gọi POST jobs from_stage=summarize rồi mở Tất cả. Nhãn Đang xử lý lại vẫn nhìn thấy và nằm đúng một lần trong tên link. Danh sách poll 5 giây, tự về nhãn hoàn thành. Một vùng thông báo polite chung báo cuộc họp vừa kết thúc; không tạo vùng status cho từng dòng. Lượt poll không đổi không lặp câu. Nếu cùng cuộc họp chạy lại lần nữa, vùng xóa câu cũ lúc bắt đầu để thông báo lần kết thúc tiếp theo.

Tiêu điểm bàn phím ở dòng đang chọn không đổi khi poll. Các kiểm số vùng/đổi chữ/focus dùng component MSW; spec E2E trên kiểm nhãn tự đổi và không reload. Bộ lọc Đang xử lý chỉ gửi status=processing, meeting ready đang chạy lại xem ở Tất cả hoặc Hoàn thành.

## 2. Bản sửa tóm tắt còn sau khi tạo lại

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/summary-edit-rerun.spec.ts --retries=0
```

Upload đến ready, bấm Chỉnh sửa tổng quan và lưu. Spec gọi POST jobs summarize bằng page.request, chờ succeeded. GET và UI vẫn là toàn nội dung đã sửa, version giữ bản đã lưu, không reload. Trên mobile chọn tab Tóm tắt để xem. Worker fake kiểm luồng ứng dụng, không tạo bằng chứng chất lượng AI.

Đây là lưu trước rồi chạy lại, được main hỗ trợ. Lỗi lưu đồng thời lúc worker ghi thuộc PR #100, kiểm riêng bằng PostgreSQL có điều khiển thứ tự; không suy ra từ demo tuần tự này.

## 3. Khi bản sửa bị từ chối vì dữ liệu đã đổi

```powershell
npm.cmd test -- src/features/meetings/SummaryRerunConflict.test.tsx src/features/meetings/ReplacedTasks.test.tsx
```

MSW tái hiện 409 summary version cũ: giữ chữ, Xem bản mới đọc riêng và hiện nội dung để đối chiếu. Để sau giữ version cũ; Tiếp tục với bản nháp chỉ nhận version vừa xem, vẫn phải bấm Lưu riêng. GET lỗi giữ nháp và cho thử lại. Cache cập nhật không tự đổi version của editor.

Công việc bị 404 hoặc 409: Tải lại danh sách công việc chỉ đọc phần đó. Nếu id cũ mất, nháp ở ô chỉ đọc để chép, kèm người phụ trách/hạn; không áp lên id mới. Đóng bản nháp cũ khi không cần nữa. GET lỗi vẫn giữ editor. Không tải lại cả trang khi đang có nháp.

## 4. Kiểm khả năng tiếp cận và dọn dữ liệu

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/rerun-states-accessibility.spec.ts --retries=0
```

Spec axe dùng response tổng hợp để giữ trạng thái; không dùng làm bằng chứng API đúng. Có trạng thái danh sách, hộp xung đột tóm tắt và nháp công việc bị thay; kiểm desktop/mobile Chromium, bật color-contrast. Kết quả tự ghi trong test-results.

Mỗi spec xóa meeting/user trong finally. Stack dừng API/worker và dọn storage thử riêng. Người chạy dọn đúng PostgreSQL E2E của mình; không xóa backend/appdata. JSON đã soát ở docs/evidence/final, log/capture đầy đủ giữ tại SE-local/se-day23.
