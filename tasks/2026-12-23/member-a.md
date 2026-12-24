# 2026-12-23 · Member A: giao diện nhóm, chia sẻ cuộc họp và chat (Đợt 25)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số việc:** 11. Mỗi việc ít nhất một commit; việc có nhiều message gợi ý thì tách đúng theo các message đó.
- **Thiết kế:** [`docs/superpowers/specs/2026-12-23-sharing-groups-chat-design.md`](../../docs/superpowers/specs/2026-12-23-sharing-groups-chat-design.md). Đọc hết trước khi làm. Khi file này khác thiết kế thì theo thiết kế.
- **Điều kiện bắt đầu:** xong Bước 0, và PR hợp đồng API của C (việc 1 của C) đã vào `main`. Không phải chờ code của B: việc 1–5 và 7–10 chạy trên API giả lập.
- **Hạn (nộp dự án 26/12, tổng duyệt 25/12):**
  - 23/12, 21:00: PR #123 vào `main` (Bước 0).
  - 24/12, 15:00: PR Đợt 1 (việc 1–6).
  - 24/12, 21:00: PR Đợt 2 (việc 7–11).
  - Trễ mốc nào thì báo C ngay, không đợi tới hạn.
- **Mở PR:** một PR cho Đợt 1, một PR cho Đợt 2. PR Đợt 1 merge sau PR Đợt 1 của B, vì việc 6 cần API thật.

## Bước 0: đưa PR #123 vào `main`

**Đã hoàn thành:** PR #123 được merge bằng merge commit `4c3dfd3` ngày 23/12 sau khi người phụ trách được cấp quyền.

Ban đầu PR #123 xung đột với `main` ở đúng một file, `frontend/src/features/export/ExportMenu.tsx`, do PR #129 thêm xuất PDF.

```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

- Giữ cách của A: danh sách lấy từ `export_formats` của `/config` rồi `formats.map(...)`.
- Thêm `'pdf'` vào danh sách đang là `['txt', 'json', 'md']`, giữ nhãn "Bản in (.pdf)" của `main`.
- Chạy `npx vitest run src/features/export`, đẩy lên, báo C merge khi CI xanh.

## Quy ước cho mọi việc

- Lệnh kiểm tra, chạy trong `frontend/`: `npm run lint && npm run format:check && npm run typecheck && npm test && npm run build`.
- Type lấy từ `src/api/schema.d.ts`, không tự khai báo lại.
- Mỗi màn hình có đủ trạng thái đang tải, rỗng, lỗi. Lỗi hiện câu tiếng Việt từ `src/api/errors.ts`, không hiện `message` của server.
- Không ghi tên nhóm, email, nội dung tin nhắn ra console, URL hay `localStorage`.

## Đợt 1: nhóm và chia sẻ

### 1. [x] Trang Nhóm (FE-21)

- **Việc:** route `/groups` và `/groups/:groupId`, mục "Nhóm" trên thanh đầu trang. Tạo và đổi tên nhóm; xem thành viên; chủ nhóm thêm người bằng email, xóa người, xóa nhóm; thành viên rời nhóm.
- **File:** `src/App.tsx`, `src/components/Topbar.tsx`, thư mục mới `src/features/groups/`, trang mới trong `src/pages/`.
- **Xong khi:**
  - Email chưa có tài khoản, người đã ở trong nhóm, nhóm đủ 50 người: mỗi trường hợp có thông báo riêng và giữ nguyên email đang nhập.
  - Xóa nhóm, xóa người, rời nhóm đều hỏi lại trước khi làm.
  - Hộp thoại thêm người nói rõ người mới xem được các cuộc họp đã chia sẻ cho nhóm.
  - Người không phải chủ nhóm không thấy nút thêm, xóa, đổi tên.
- **Message:**
  - `feat(frontend): list groups and create one (FE-21)`
  - `feat(frontend): show group members and add them by email (FE-21)`
  - `feat(frontend): rename, leave and delete a group (FE-21)`

### 2. [x] Hộp thoại Chia sẻ (FE-21)

- **Việc:** nút "Chia sẻ" cạnh "Xuất biên bản" trong trang cuộc họp. Hộp thoại chọn nhóm hoặc nhập email, liệt kê đang chia sẻ cho ai, thu hồi từng dòng.
- **File:** `src/pages/MeetingDetailPage.tsx`, thư mục mới `src/features/sharing/`.
- **Xong khi:**
  - Có câu "Người nhận xem được biên bản và nghe được bản ghi. Chỉ chia sẻ khi người tham gia đã đồng ý."
  - Chia sẻ lại cho cùng nơi không sinh dòng thứ hai.
  - Chưa có nhóm nào thì có đường dẫn tới trang Nhóm.
  - Đóng hộp thoại thì tiêu điểm về nút "Chia sẻ".
- **Message:**
  - `feat(frontend): share a meeting with a group or a person (FE-21)`
  - `feat(frontend): list and revoke the shares of a meeting (FE-21)`

### 3. [x] Mục "Được chia sẻ với tôi" (FE-21)

- **Việc:** trang `/meetings` có hai mục "Của tôi" và "Được chia sẻ với tôi", dùng `GET /meetings?scope=`. Mục sau ghi tên chủ cuộc họp, không có nút tạo hay xóa.
- **File:** `src/pages/MeetingListPage.tsx`.
- **Xong khi:** mục đang chọn nằm trên URL nên tải lại trang vẫn giữ; tìm kiếm và phân trang chạy ở cả hai mục; chuyển mục thì về trang 1.
- **Message:** `feat(frontend): list the meetings shared with me (FE-21)`

### 4. [x] Chế độ chỉ xem (FE-21)

- **Việc:** khi `access` là `viewer`, trang cuộc họp có dải "Được chia sẻ bởi <tên> · Chỉ xem" và ẩn mọi thao tác ghi.
- **Chỗ phải sửa:** `src/pages/MeetingDetailPage.tsx` (đổi tên, xóa, `JobStatusCard`, `ExportMenu` bỏ "Bản AI gốc"), `Transcript.tsx` (sửa câu, đổi tên người nói, "Xem bản AI gốc"), `RemoteSummary.tsx`, `RemoteTasks.tsx`, `NotesPanel.tsx` (bỏ mục Lịch sử, không gọi `/edits`), `MeetingProcessingPage.tsx` (bỏ mọi nút chạy lại).
- **Xong khi:**
  - Test duyệt mọi nút trong trang ở chế độ chỉ xem và không thấy nút ghi nào.
  - Nghe lại, tìm trong transcript và xuất file vẫn chạy.
  - Bị thu hồi khi đang mở (API trả 404): hiện "Không tìm thấy cuộc họp", không còn nội dung cũ trên màn hình.
- **Message:**
  - `feat(frontend): open a shared meeting in view-only mode (FE-21)`
  - `feat(frontend): hide history and the AI original from viewers (FE-21)`
  - `fix(frontend): clear a meeting from the screen once its share is revoked (FE-21)`

### 5. [x] API giả lập và test giao diện (FE-21)

- **Việc:** thêm API nhóm và chia sẻ vào `src/mocks/handlers.ts`, dữ liệu lấy từ `contracts/fixtures/api/`. Bản demo dùng được cả hai vai chủ và người xem.
- **Nên làm trước việc 1**, rồi bổ sung test dần theo từng việc.
- **Xong khi:** mỗi việc 1–4 có test cho trường hợp đúng và từng lỗi nêu trên; axe không có vi phạm ở trang Nhóm, hộp thoại Chia sẻ và trang chỉ xem; độ phủ không dưới ngưỡng 88 / 84.
- **Message:**
  - `test(frontend): mock the group and sharing endpoints (FE-21)`
  - `test(frontend): the group page, share dialog and view-only page pass axe (FE-21)`

### 6. [x] Test trình duyệt với hai tài khoản (FE-21, PRIV-18)

- **Bắt đầu khi:** PR Đợt 1 của B đã vào `main`.
- **Việc:** spec mới trong `frontend/e2e/flows/`, API thật, hai `browserContext` với hai tài khoản. Thêm vào nhóm `slow` trong `playwright.config.ts`. `e2e/fixtures.ts` hiện chỉ đăng nhập được một tài khoản; tài khoản thứ hai tạo qua trang Đăng ký.
- **Kịch bản:** Lan tạo nhóm, thêm Minh, chia sẻ cuộc họp; Minh mở, nghe, xuất file, không thấy nút sửa; Lan thu hồi; Minh tải lại thì không còn xem được, danh sách cũng không còn.
- **Xong khi:** chạy 5 lần liên tiếp với `--retries=0` đều đạt.
- **Message:** `test(frontend): e2e, a second account views a shared meeting until it is revoked (FE-21, PRIV-18)`

## Đợt 2: chat

Bắt đầu ngay khi PR Đợt 1 của A đã merge; việc 7–10 chạy trên API giả lập nên không phải chờ B.

### 7. [x] Danh sách hội thoại (FE-22)

- **Việc:** route `/messages`, mục "Tin nhắn" trên thanh đầu trang. Mỗi dòng có tên người hoặc nhóm, tin cuối, giờ, số chưa đọc. Nút "Tin nhắn mới" nhập email để mở hội thoại; trang Nhóm có nút mở hội thoại của nhóm.
- **File:** thư mục mới `src/features/chat/`, trang mới trong `src/pages/`.
- **Xong khi:** hỏi lại mỗi 15 giây, dừng khi tab bị ẩn; tin cuối là thẻ cuộc họp thì ghi "Đã gửi một cuộc họp"; danh sách rỗng có hướng dẫn.
- **Message:**
  - `feat(frontend): list conversations with their last message (FE-22)`
  - `feat(frontend): start a conversation by email or from a group (FE-22)`

### 8. [x] Khung chat (FE-22)

- **Việc:** route `/messages/:conversationId`. Hiện tin theo `seq`, gửi tin, cuộn lên để tải tin cũ bằng `before`, lấy tin mới bằng `after` mỗi 3 giây.
- **Xong khi:**
  - Tin gửi hiện ngay với trạng thái "Đang gửi". Gửi lỗi thì có nút "Gửi lại", dùng lại đúng `client_message_id` cũ nên không sinh tin thứ hai.
  - Enter gửi, Shift+Enter xuống dòng. **Không gửi khi đang gõ dấu tiếng Việt** (`event.isComposing`).
  - Tin mới đến khi người dùng đang đọc tin cũ thì không tự cuộn, chỉ hiện nút "Có tin mới".
  - Quá 2000 ký tự thì báo và chặn gửi. Nhận 429 thì giữ nguyên chữ đang gõ và báo số giây phải chờ.
  - Tin chứa `<script>` hoặc thẻ HTML hiện nguyên văn.
- **Message:**
  - `feat(frontend): read a conversation and poll for new messages (FE-22)`
  - `feat(frontend): send messages and retry a failed one without duplicates (FE-22)`
  - `feat(frontend): load older messages and keep the scroll position (FE-22)`

### 9. [x] Thẻ cuộc họp trong chat (FE-22)

- **Việc:** nút đính kèm trong khung chat mở danh sách cuộc họp của mình để gửi. Hộp thoại Chia sẻ thêm nút "Gửi vào tin nhắn".
- **Xong khi:** trước khi gửi có câu báo người nhận sẽ xem được cuộc họp; thẻ có tiêu đề, ngày, trạng thái, bấm vào mở cuộc họp; `available=false` thì hiện "Không còn được chia sẻ" và không bấm được.
- **Message:** `feat(frontend): send a meeting as a card in a conversation (FE-22)`

### 10. [x] Số tin chưa đọc (FE-22)

- **Việc:** số trên mục "Tin nhắn" và trên từng hội thoại. Gọi `PUT /conversations/{id}/read` khi đã thấy tin cuối và tab đang hiện.
- **Xong khi:** tab bị ẩn thì không đánh dấu đã đọc; quá 99 hiện "99+"; trình đọc màn hình đọc "3 tin chưa đọc", không chỉ đọc số.
- **Message:** `feat(frontend): show unread counts and mark conversations as read (FE-22)`

### 11. [x] Test trình duyệt và bàn phím cho chat (FE-22, PRIV-19)

- **Bắt đầu khi:** PR Đợt 2 của B đã vào `main`.
- **Kịch bản:** hai tài khoản nhắn qua lại; gửi thẻ cuộc họp, người kia mở được; thu hồi thì thẻ thành "Không còn được chia sẻ"; làm hết các bước chỉ bằng bàn phím; khung nhỏ 375 px không tràn ngang.
- **Xong khi:** 5 lần liên tiếp với `--retries=0` đều đạt; axe không có vi phạm.
- **Message:**
  - `test(frontend): e2e, two accounts chat and share a meeting card (FE-22, PRIV-19)`
  - `test(frontend): the chat works by keyboard and on a narrow screen (FE-22)`

## Việc chung (không tính commit)

- Đọc PR hợp đồng của C, thấy thiếu field nào thì comment ngay trên PR đó, kể cả khi đã merge.
- Thấy API thật khác hợp đồng thì báo B trên PR, không sửa riêng ở giao diện.
- Tick `[x]` và ghi hash commit vào file này, trên nhánh `vantuong`.

## Tiến độ chuẩn bị Bước 0 — 23/12

- Bản gỡ conflict PDF: `3157e4e`; giữ `export_formats` và `formats.map(...)`, bổ sung PDF và giữ nhãn “Bản in (.pdf)” từ main.
- Đã nhận main `3686a60`, gồm cập nhật consent/privacy của C. 518 test / 95 file, lint, format và build local đạt; coverage dòng 91,43%, nhánh 86,92%. [Bằng chứng](../../docs/evidence/final/pr123-publish-2026-12-23.json).
- Tại thời điểm chuẩn bị, Bước 0 **chưa hoàn thành**; hiện PR #123 đã merge ở `4c3dfd3`. Tại thời điểm chuẩn bị chưa bắt đầu việc 1–11; tiến độ tiếp theo ghi ở mục bên dưới. Chưa triển khai 12 nhóm audit đang để sau. Commit đồng bộ không tính chỉ tiêu công việc.

## Tiến độ Đợt 1 local — 23/12

Người phụ trách đã cho phép tiếp tục FE-21 ở local trước khi PR #123 merge. Các dấu hoàn thành 1–6 ghi kết quả đã kiểm chứng. PR #123 đã merge, không đưa FE-21 vào PR cũ; ngày 23/12 người phụ trách đã yêu cầu kiểm tra lại rồi push/mở PR riêng cho Đợt 1.

- Việc 1 — Nhóm: `4e5a32e`, `4f57ddf`, `4539155`.
- Việc 2 — Chia sẻ: `6ed2502`, `f38ab5b`.
- Việc 3 — Danh sách được chia sẻ: `a6faa80`.
- Việc 4 — Chỉ xem và thu hồi: `4a5a6f5`, `2277b01`, `cffb9c3`.
- Việc 5 — Mock/test/axe: `b92a9ac`, `4793080`.
- Việc 6 — Hai tài khoản thật: `fbf45c6`.

Kiểm tra: 549 test đạt; coverage dòng 91.22%, nhánh 86.86%; lint/format/typecheck/build và gen API đạt. E2E Linux containers đạt 5/5 không retry; API/DB thật, pipeline fake. 12 ảnh Chromium desktop/mobile không vi phạm axe, lỗi trang hoặc tràn ngang. [Chi tiết và giới hạn](../../docs/frontend/FE-21.md).

Bước 0 đã hoàn thành tại `4c3dfd3`; Đợt 1 được phép push/mở PR riêng sau kiểm tra cuối. Việc 7–11 (FE-22) chưa bắt đầu vì chờ Đợt 1 của A merge; 12 nhóm audit cũ chưa làm. Không tự merge PR Đợt 1.

### Kiểm tra trước PR riêng

Đã đồng bộ main sau PR #123 (`4c3dfd3`) không conflict, source FE-21 không đổi. Kiểm lại 549 test/102 file, lint/format/typecheck/build và API drift đều đạt; coverage 91,22% dòng / 86,86% nhánh. Bộ E2E 5/5 không retry giữ nguyên do source và cấu hình không đổi. [Bằng chứng trước PR](../../docs/evidence/final/fe21-pr-ready-2026-12-23.json). Push/mở PR Đợt 1 theo yêu cầu người phụ trách, không tự merge; 7–11 vẫn chưa bắt đầu.

## Tiến độ Đợt 2 local — 24/12

Đợt 1 đã merge qua PR #135; nhánh đã nhận main `d6ac797` gồm API chat PR #134 và seed PR #138 trước khi làm Đợt 2. Việc 7–11 bên trên được tick theo kết quả triển khai/kiểm chứng local; chưa có nghĩa đã được CI GitHub hay nhóm trưởng merge.

- Việc 7 — Danh sách/mở hội thoại: `04d12d4`, `c733a47`.
- Việc 8 — Đọc/gửi/lịch sử: `f5510ac`, `cf9f298`, `92ba139`.
- Việc 9 — Thẻ cuộc họp: `2a91dd1`.
- Việc 10 — Chưa đọc/đánh dấu: `75a08ca`.
- Việc 11 — E2E hai tài khoản: `d5b6bb6`; axe/bàn phím/mobile: `f00d190`.
- Sửa lỗi phát hiện qua QA: `0d44e5c` (h1 mobile), `a76e950` (cache chia sẻ, router state và response muộn sau mất quyền), `6a75117` (giữ tin cuối khi ô soạn đổi chiều cao, vẫn giữ vị trí đang đọc tin cũ).

Người phụ trách chọn **giữ local đến khi hoàn tất**, thay cho mốc mở PR nháp sớm sau việc 8 của issue #137. Sau kiểm tra, đã cho phép push và mở [PR #141](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/141); không tự merge. Hồ sơ chi tiết và giới hạn nằm ở [FE-22](../../docs/frontend/FE-22.md).

Kiểm cuối sau sửa cuộn: 577 test / 107 file; coverage 91,39% dòng / 85,36% nhánh; lint/format/typecheck/build/gen API đều đạt, schema không drift. E2E bản cuối 5/5 liên tiếp không retry; 16 ảnh 1440/375 không axe/overflow/page error. [Bằng chứng](../../docs/evidence/final/fe22-local-2026-12-24.json). Đây là kết quả local, chưa xác nhận CI GitHub.

### Sửa CI sau mở PR #141

- Commit `6f8576f`: Gitleaks nhận nhầm SHA-256 của file nguồn trong báo cáo FE-22. Đã tính lại xác nhận khớp; chỉ miễn đúng fingerprint tại commit/file/rule/dòng gốc. Không đổi workflow, không tắt rule hoặc miễn cả file.
- Tái hiện đúng image CI: red exit 1/1 finding; green cùng 13 commit exit 0/no leaks. Lint frontend và 26 test chat đạt; các job chức năng của CI đầu đã xanh, chỉ scan báo nhầm. Mã chức năng không đổi; không tuyên bố CI sau push đã đạt. [Bằng chứng](../../docs/evidence/final/fe22-gitleaks-2026-12-24.json).
