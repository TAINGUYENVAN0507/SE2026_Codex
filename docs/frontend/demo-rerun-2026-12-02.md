# Demo các trạng thái chạy lại — 02/12/2026

Chỉ dùng tài khoản và WAV tổng hợp của E2E. Không dùng audio thật để demo. Worker fake kiểm luồng ứng dụng, không chứng minh chất lượng nhận dạng hoặc tóm tắt AI thật.

## Chuẩn bị

- Theo `frontend/README.md`: PostgreSQL E2E riêng, uv, ffprobe và Chromium; giữ cổng 14173/18000 trống.
- Đặt E2E_DATABASE_URL tới database mới có `e2e` trong tên, SEED_DEMO_PASSWORD ngẫu nhiên trong môi trường. Không ghi mật khẩu vào tài liệu/log.
- Không đặt E2E_MANUAL_WORKER. Stack tự bật API và worker, dùng storage tạm riêng.
- Chạy từ `frontend/`; PowerShell dùng `npx.cmd` nếu `npx.ps1` bị chặn. Các lệnh sau dùng retries=0, không chạy đồng thời vì chung cổng.

## 1. Tạo lại tóm tắt thành công

Kịch bản fake: `summary_fail_once`.

```powershell
$env:FAKE_SCENARIO='summary_fail_once'
npx.cmd playwright test e2e/flows/summary-retry-success.spec.ts --retries=0
```

1. Upload file tổng hợp, chờ cuộc họp partial và nút Tạo lại tóm tắt.
2. Bấm một lần: một POST nhận 202, bảng báo đang tạo, nút tạo lại ẩn.
3. Khi job thành công: nội dung mới tự hiện, cuộc họp ready, không tải lại trang.

Nếu job đã được tab khác tạo, 409 có details.job sẽ chuyển sang theo dõi job đó. Nếu không đọc được job vì lỗi không tạm thời, bảng thôi theo dõi và hiện thông báo an toàn; 503/mạng vẫn tự đọc lại theo backoff. Hai nhánh phụ này có MSW, không gán thành kết quả của spec E2E trên.

Kết quả kỹ thuật: `summary-retry-success-result.json` trong `frontend/test-results/` sau lượt tương ứng.

## 2. Sửa bị từ chối trong lúc chạy lại

Kịch bản fake: `slow`.

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/rerun-edit-refused.spec.ts --retries=0
```

1. Upload đến ready. Spec gọi POST jobs từ asr bằng page.request; UI không có nút chạy lại toàn bộ.
2. Mở sửa một đoạn và nhập bản nháp khi job còn chạy. Bấm lưu: 409 JOB_ALREADY_ACTIVE, câu tiếng Việt rõ, nháp còn nguyên và không mở hộp xung đột phiên bản.
3. Khi job xong: đoạn mới có id mới tự hiện. Bản nháp cũ giữ trong ô chỉ đọc để chép; không tự áp lên đoạn mới.
4. Trường hợp lưu id cũ nhận 404 có thông báo Transcript đã được xử lý lại và nút Tải lại transcript. Nhánh 404 này được kiểm bằng MSW và axe riêng; không phải response của lần PATCH 409 trong spec trên.

Kết quả: `rerun-edit-refused-result.json`. E2E không chặn request/response API.

## 3. Upload nhận lỗi dùng lại key

Kịch bản fake: `slow`.

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/upload-reused-key.spec.ts --retries=0
```

1. Spec upload một file bằng page.request để tạo key đã dùng.
2. Giao diện chọn file khác. Playwright **chỉ đổi header Idempotency-Key của POST đầu**, giữ nguyên body và response API thật; đây là cách tái hiện lỗi, không phải tính năng cho người dùng nhập key.
3. API trả 422 IDEMPOTENCY_KEY_REUSED. UI hiện câu trung tính, giữ file/tên và không chuyển trang.
4. Bấm Thử tải lại: key mới, 201, đúng hai cuộc họp của owner tổng hợp. Kiểm cả key nội bộ trước khi bị route đổi để tránh test xanh nhầm nếu UI không xoay key.

Kết quả: `upload-reused-key-result.json`.

## 4. Danh sách trong lúc chạy lại — bổ sung 03/12/2026

Kịch bản fake: `slow`. API và worker chạy thật với dữ liệu tổng hợp, không đặt E2E_MANUAL_WORKER.

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/meeting-list-rerun.spec.ts --retries=0
```

1. Upload WAV tổng hợp, chờ ready. Spec gọi POST jobs từ summarize bằng page.request; không có nút chạy lại toàn bộ trên danh sách.
2. Vào Cuộc họp/Tất cả: dòng ready vẫn mở được và hiện chữ “Đang xử lý lại”. Link tham chiếu nhãn trạng thái để công cụ hỗ trợ đọc được.
3. Job kết thúc: danh sách tự đọc lại mỗi 5 giây và nhãn về “Đã hoàn thành”, không tải lại trang. Không đổi trạng thái meeting sang processing khi rerun.
4. Bộ lọc “Đang xử lý” gửi status=processing nên chỉ có cuộc họp xử lý lần đầu. Muốn xem ready đang chạy lại, chọn Tất cả hoặc Hoàn thành. Hành vi bộ lọc được kiểm MSW, không gán thành bước đã kiểm ở spec E2E này.

Kết quả kỹ thuật: meeting-list-rerun-result.json. Spec dùng response API thật, đếm navigation sau khi vào danh sách để xác nhận không reload. Spec axe bên dưới dùng response tổng hợp riêng để giữ nhãn đủ lâu; không nhầm hai loại bằng chứng.

## Kiểm khả năng tiếp cận

```powershell
$env:FAKE_SCENARIO='slow'
npx.cmd playwright test e2e/flows/rerun-states-accessibility.spec.ts --retries=0
```

Axe chạy trên Chromium ở 1280px, bật kiểm tương phản, cho bốn trạng thái: đang theo dõi job, lỗi sửa 409, thông báo transcript đã bị thay và nhãn danh sách đang xử lý lại (bổ sung 03/12). Link cuộc họp có accessible description tham chiếu nhãn. Spec dùng response tổng hợp để giữ các trạng thái đủ lâu cho axe; không dùng nó làm bằng chứng API đúng. Vai trò status/alert được kiểm cùng giao diện.

## Dọn sau demo

Spec xóa meeting và user tổng hợp trong finally. Stack dừng tiến trình và dọn storage tạm; người chạy dừng/xóa đúng PostgreSQL E2E đã tạo theo README. Không xóa `backend/appdata` phát triển. Kết quả mỗi lượt ở test-results; bản tổng hợp đã soát ở `docs/evidence/final/`.
