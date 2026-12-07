# 2026-12-04 · Member A: vùng thông báo của danh sách, tiêu điểm khi danh sách poll, tóm tắt và công việc bị đổi bởi lần chạy lại, E2E bản sửa tóm tắt còn sau khi tạo lại (Đợt 23, sau hạn nộp)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:** #97 (B) và #98 (A) đã vào `main` (`171bab7`, `a704f48`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Frontend: lint, format, typecheck, build; **413 passed / 67 file**, 0 skipped; `gen:api` không drift. Coverage dòng 89,01 %, nhánh 85,08 % (ngưỡng 88 / 84).
  - E2E trên API thật, PostgreSQL 16, worker fake, `--retries=0`, mỗi lượt một database mới: `slow` 31 (gồm `meeting-list-rerun`), `permanent` 1, `transient_once` 1, `summary_fail` 2, `summary_fail_once` 1. Tổng 36 passed.
  - Backend 640 passed, 0 skipped, 0 xfailed.
- **Review #98 (C):** approve, 10 việc đúng đề, đúng 10 commit. Hai ghi chú a11y thành việc 1, 2 hôm nay.
- **Review chéo:** A review #97 sau 3,6 giờ, trong hạn. B không review #98.
- **Lỗi backend mới (giao B hôm nay):** worker ghi tóm tắt mới có thể ghi đè bản sửa tóm tắt lưu cùng lúc. B được giao: worker khóa hàng và **tăng `version`** của tóm tắt khi đổi `content`, nên request sửa mang `version` cũ sẽ nhận **409 `VERSION_CONFLICT`** (việc 1 của B). Công việc (action item) cũng vậy (việc 2 của B). Kiểm phía giao diện theo contract bằng MSW, không chờ PR của B.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng.
- **Hạn:** mở PR trong ngày 12-04.

## Bước 0
```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**.

## Việc

### 1. [x] Danh sách chỉ có một vùng thông báo (FE-16)
- **Vấn đề (review #98):** mỗi dòng danh sách có `role="status"`, nên một trang có thể có tới 20 vùng thông báo. Khi danh sách poll và nhãn đổi, trình đọc màn hình có thể đọc nhiều lần.
- **Sửa:** bỏ `role="status"` khỏi từng nhãn. Thêm **một** vùng `aria-live="polite"` cho cả danh sách, chỉ báo khi một cuộc họp chuyển từ "Đang xử lý lại" sang trạng thái khác (ví dụ "Cuộc họp X đã xử lý lại xong").
- **Test:** đúng 1 phần tử `role="status"`/`aria-live` trong danh sách 20 dòng; vùng này có chữ đúng một lần sau khi MSW đổi `running` thành `succeeded`; không có chữ khi không có gì đổi.
- **Message:** `fix(frontend): the meeting list announces a finished rerun once through a single live region (FE-16)`

### 2. [x] Nhãn trạng thái không bị đọc hai lần (FE-16)
- **Vấn đề (review #98):** nhãn nằm trong nội dung `Link` và còn được trỏ bằng `aria-describedby`.
- **Sửa:** giữ một cách (khuyến nghị: bỏ `aria-describedby`, vì nhãn đã nằm trong tên của link). Kiểm tên truy cập của link bằng `getByRole('link', { name: ... })`: có tên cuộc họp và nhãn, nhãn chỉ một lần.
- **Message:** `fix(frontend): a meeting row names its status once to assistive technology (FE-16)`

### 3. [x] Tiêu điểm bàn phím không mất khi danh sách poll (FE-16, FE-20)
- **Kiểm:** danh sách có một dòng đang chạy lại (poll 5 s). Focus vào link của dòng thứ ba; MSW trả lượt poll mới, rồi nhãn đổi. Focus vẫn ở đúng link đó, không về `body`.
- Xanh sẵn thì chỉ thêm test, ghi "xanh sẵn"; đỏ thì sửa.
- **Message:** `test(frontend): keyboard focus stays on its meeting row while the list polls (FE-16, FE-20)`

### 4. [x] Sửa tóm tắt nhận 409 vì lần chạy lại đã ghi tóm tắt mới (FE-12, FE-16)
- **Kiểm (MSW, theo contract việc 1 của B):** mở tóm tắt `version` 1, MSW đổi tóm tắt sang bản AI mới `version` 2, người dùng lưu bản sửa với `version` 1 → **409 `VERSION_CONFLICT`**:
  - hiện hộp xung đột, cho xem bản mới; chữ đã gõ còn nguyên để chép lại;
  - không ghi đè bản mới khi chưa xác nhận; đúng 1 `PUT` mỗi lần bấm.
- Xanh sẵn thì chỉ thêm test, ghi "xanh sẵn"; đỏ thì sửa.
- **Message:** `test(frontend): a summary edit refused because a rerun wrote a newer summary keeps the draft and shows the new one (FE-12, FE-16)`

### 5. [x] Sửa công việc nhận 409 hoặc 404 vì lần chạy lại đã thay danh sách công việc (FE-12, FE-16)
- **Kiểm (MSW):** lần chạy lại xóa công việc AI chưa sửa và tạo công việc mới (id mới). Lưu một công việc cũ → 404 hoặc 409 `VERSION_CONFLICT`: thông báo rõ, giữ chữ đã gõ, có nút tải lại danh sách công việc.
- Xanh sẵn thì chỉ thêm test; đỏ thì sửa (giống việc 4 ngày 12-02 cho đoạn thoại).
- **Message:** `fix(frontend): saving an action item replaced by a rerun explains it and offers to reload the list (FE-12, FE-16)`

### 6. [x] E2E trên API thật: bản sửa tóm tắt còn sau khi tạo lại tóm tắt (FE-12, FE-17)
- Kịch bản `slow`: upload, chờ `ready`, sửa tổng quan của tóm tắt và lưu; gọi `POST /meetings/{id}/jobs {"from_stage": "summarize"}` bằng `page.request`; chờ job xong. Tóm tắt trên trang vẫn là bản đã sửa (worker giữ bản sửa khi `content != ai_content`), không cần tải lại.
- Dọn trong `finally`; `--retries=0`; không đặt `E2E_MANUAL_WORKER`. Thêm spec vào `slow`.
- **Message:** `test(frontend): e2e on the real API keeps a summary edit after the summary is generated again (FE-12, FE-17)`

### 7. [x] Chạy lặp spec mới 10 lần (FE-17, VT-018)
- `meeting-list-rerun` (#98) và spec của việc 6 với `--repeat-each=10 --retries=0` trên API thật. Ghi số pass/fail và thời gian vào JSON như ngày 12-03.
- **Message:** `test(frontend): the meeting list rerun and summary edit e2e specs pass 10 runs each on the real API (FE-17, VT-018)`

### 8. [x] Kịch bản demo và tài liệu FE-12, FE-16 (FE-16)
- Bổ sung bước sửa tóm tắt rồi tạo lại tóm tắt; mô tả vùng thông báo của danh sách. Ghi kịch bản fake và spec tương ứng.
- **Message:** `docs(frontend): demo script and accessibility notes for summary edits across reruns and list announcements (FE-16)`

### 9. [x] Coverage sau việc 1–7 (FE-16)
- Đo lại; nâng ngưỡng nếu số đo trừ 1 điểm (làm tròn xuống) cao hơn 88 / 84, ngược lại giữ. Ghi số đo trong `frontend/README.md`.
- **Message:** `test(frontend): coverage after the list announcement and summary conflict work (FE-16)`

### 10. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Gate: lint, format, typecheck, test, coverage, build, `gen:api` không drift. Ghi số passed, **skipped 0**.
- **Message:** `docs(tasks): record 2026-12-04 member A results (G0)`

## Việc chung (không tính commit)

- **Review PR ngày 12-04 của B trong 18 giờ** kể từ lúc B mở, comment trên GitHub.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.


## Kết quả thực hiện — 05/12/2026 cho đợt 04/12

Đồng bộ main e0fee97 trước khi làm. Đúng 10 commit theo phân công; chưa push/mở PR, không merge. Thực hiện chậm hơn ngày phân công; không ghi lùi thời gian.

| Việc | Commit | Kết quả |
| --- | --- | --- |
| 1 | `9851bbde0d7428e1b7b1a80c66ddffae06876d6e` | Một vùng polite cho 20 dòng, chỉ thông báo khi kết thúc; baseline đỏ 2 ca. |
| 2 | `0eb128dcb2d9196a433f440d5186e6fd463b4ce1` | Tên link có nhãn một lần, bỏ mô tả lặp; 6 ca đỏ/xanh. |
| 3 | `58b95602a4e7766644f232f6a510ab7b3f79dc6b` | Focus dòng thứ ba giữ qua poll và terminal; xanh sẵn. |
| 4 | `884ba3505c6429491dd1f1a6af16eceb81dcf0f5` | 409 summary giữ nháp/version, xem bản mới và xác nhận trước khi lưu lại; có sửa sản phẩm. |
| 5 | `de4971a84b90e4acf1d74a85e0b1879f305d6f30` | 404/409 task có đọc lại riêng; nháp id cũ giữ để chép; GET lỗi thử lại. |
| 6 | `6950fbba507b0613225a24a3fdcf7ecd32a84376` | E2E main: lưu summary rồi rerun giữ toàn content/version, không reload. |
| 7 | `94c3fb9c71e9961a79e136307644e4911a03d397` | Hai spec × 10 = 20 passed/0 fail/skip/flaky; thêm hồi quy lượt chạy lại tiếp và kiểm axe. |
| 8 | `e0af12a5eeb9e6fe425536ccd02d9a694a1cb10e` | Demo và docs FE-12/FE-16, phân biệt tuần tự/race và response tổng hợp. |
| 9 | `2d93232cccb27dd2543b913f270c9c9047cd7ae2` | 423 passed/70 file, coverage 89.59/85.21, giữ ngưỡng 88/84. |
| 10 | commit này | Tick/hash và báo cáo gate cuối. |

Gate local: lint, format, typecheck, build, gen:api không drift đều đạt. test:coverage chạy toàn suite **423 passed/70 file, 0 skipped**, lines **89,59%**, branches **85,21%**, giữ **88/84** theo floor(số đo−1); không đổi include/exclude. Hai lượt toàn suite trước có lỗi vùng loading/test cũ, đã sửa và chạy lại đạt; giữ log UTF-8 tại SE-local/se-day23.

E2E slow trên API/PostgreSQL 16 thật, worker fake: meeting-list-rerun và summary-edit-rerun mỗi spec 10 lượt, tổng **20 passed, 0 failed/skipped/flaky, retries=0**. Lưu trước rồi chạy lại đã được main hỗ trợ, không cần nhập nhánh B vào vantuong. PR100 sửa race lưu đồng thời, kiểm riêng. Owner/meeting/storage/container QA đã dọn; tập tên thư mục appdata phát triển 144/155 không đổi (không phải hash toàn bộ file).

Axe và ảnh Chromium desktop/mobile kiểm trạng thái mới; 0 serious/critical, color-contrast bật. Response tổng hợp chỉ dùng giữ trạng thái cho axe. Chưa kiểm screen reader vật lý/toàn WCAG; pipeline fake không đo chất lượng AI. Ảnh/log đầy đủ giữ ngoài repo ở SE-local/se-day23.

Review chéo B #100 tại 11d3400 đã đăng COMMENTED **11:28:02 ngày 05/12**, sau **21 giờ 01 phút 32 giây**, muộn hơn hạn 18 giờ. 86 test PostgreSQL chọn đạt, 0 skip/xfail; Ruff/OpenAPI đạt. Không dùng thay suite 653 test của B. [Review đã đăng](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/100#pullrequestreview-6200473405), [báo cáo](../../docs/frontend/reviews/PR-100-2026-12-05.md). Không approve/merge.

Bằng chứng: [gate](../../docs/evidence/final/frontend-gates-2026-12-05.json), [20 lượt](../../docs/evidence/final/frontend-list-summary-repeat-2026-12-05.json), [coverage](../../docs/frontend/coverage-2026-12-05.json). Các mốc đỏ/xanh và giới hạn được ghi trong gate. Chưa có CI PR đợt này vì chưa push.
