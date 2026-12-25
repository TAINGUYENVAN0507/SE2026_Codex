# 2026-12-24 · Member A: app trên điện thoại thật và giao diện màn nhỏ (Đợt 26)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Hạn:** 25/12, 12:00, để kịp tổng duyệt buổi chiều. Trễ thì báo C ngay.
- **Đọc trước:** [`docs/mobile.md`](../../docs/mobile.md). App mở đúng giao diện web, nên sửa trong `frontend/` là app có ngay, không phải cài lại.
- **Điều kiện bắt đầu:** PR #142 đã vào `main`.

```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

## 1. [ ] Thử APK trên điện thoại Android thật (FE-23)

- **Việc:** tải `bien-ban.apk` theo mục 1 và 2 của `docs/mobile.md`, nối vào máy chủ của C hoặc máy mình, rồi đi hết các bước:
  1. Nhập máy chủ, đăng ký, đăng nhập.
  2. Tải lên một file có sẵn trong máy.
  3. Ghi âm 3 phút, tắt màn hình 2 phút ở giữa, dừng, nghe thử, tải lên. Bản ghi phải đủ 3 phút và nghe được đoạn lúc tắt màn hình.
  4. Mở biên bản, sửa một câu, xuất PDF, gửi qua Zalo.
  5. Tạo nhóm, chia sẻ cuộc họp, nhắn tin.
  6. Tắt Wi-Fi rồi mở lại app.
- **Xong khi:** có bảng kết quả từng bước trong `docs/evidence/mobile-2026-12-25.md`, ghi tên máy và bản Android. Bước nào hỏng thì ghi đúng hiện tượng, kèm ảnh.
- **Riêng tư:** chỉ ghi âm giọng của mình đọc một đoạn bịa. Ảnh chụp không có email hay tên người thật.
- **Message:** `test(mobile): record the run on a real Android phone (FE-23)`

## 2. [x] Sửa giao diện màn nhỏ tìm thấy ở việc 1 (FE-23)

- **Việc:** trên máy rộng 360 đến 430 px, ưu tiên: chữ dưới 12 px, nút thấp hơn 44 px, thanh đầu trang tràn, khung chat bị bàn phím che, bảng công việc tràn ngang.
- **Đã thấy sẵn** trên ảnh máy ảo Android của PR #142 (rộng 411 px), sửa luôn không cần chờ việc 1:
  1. Trang chi tiết: chữ "Cuộc họp" ở nút quay lại chạm sát nút "Chia sẻ".
  2. Thanh đầu trang: menu và nút đăng xuất chiếm hai dòng, ba mục menu dính nhau.
  3. Mở app lần đầu, chưa từng đăng nhập, vẫn thấy "Phiên đăng nhập đã hết hạn". Chỉ báo câu này khi trước đó đã đăng nhập (`features/auth/useEndSession.ts`). Các test trong `SessionExpiry.test.tsx` phải giữ xanh; thêm test cho lần mở đầu tiên. Lỗi này có cả trên web.
  4. Ghi âm xong, cuộc họp có tên mặc định "Ban ghi 1798100212260". Đổi thành dạng "Bản ghi 24-12-2026 15.16" ở `useRecorder.ts` và `useNativeRecorder.ts`; tên file không chứa dấu `:` hay `/`.
  5. Ghi âm xong vẫn hiện "Xác nhận sự đồng ý rồi bấm bắt đầu.", trong khi nút đã là "Ghi lại".
  6. Transcript: ô chọn người nói bị cắt chữ ("Chưa xá…"). Giữ chữ 16px, vì nhỏ hơn thì iPhone tự phóng to cả trang (`flows/touch-inputs.spec.ts`); nới chiều rộng ô.
- **File:** `frontend/src/index.css` và component liên quan. Không đổi bố cục trên máy tính.
- **Xong khi:** mỗi chỗ sửa có ảnh trước và sau ở 390 px; `npm run lint && npm run format:check && npm run typecheck && npm test && npm run build` xanh.
- **Message:** mỗi màn hình một commit, ví dụ `fix(frontend): keep the chat box above the keyboard on phones (FE-23)`

## 3. [x] Test trình duyệt ở cỡ điện thoại (FE-23)

- **Việc:** thêm `frontend/e2e/flows/phone.spec.ts`, khung 390 x 844. Ở mỗi trang (danh sách, tạo cuộc họp, chi tiết, nhóm, chat, cài đặt): không có cuộn ngang, các nút chính bấm được.
- **Xong khi:** test nằm trong kịch bản `slow` của `playwright.config.ts` và xanh trên CI. Bỏ một chỗ sửa ở việc 2 thì test phải đỏ.
- **Message:** `test(frontend): check every page at phone width (FE-23)`

## Tiến độ local — 24/12

Nhánh `vantuong` đã cập nhật fast-forward lên `origin/main` (`79fb744`) gồm PR #142 và PR #143. Các dấu `[x]` ở việc 2 và 3 phản ánh kết quả triển khai và kiểm chứng local; chưa push/mở PR nên chưa có kết quả CI GitHub hoặc merge của nhóm trưởng.

- **Việc 1 (chưa làm — giữ `[ ]`):** không có điện thoại Android vật lý để cài và thử `bien-ban.apk` thực tế; cần báo nhóm trưởng C để sắp xếp kiểm trên thiết bị thật trước buổi tổng duyệt. Không mô phỏng hay bịa bảng kết quả thiết bị thật.
- **Việc 2 (đủ 6 lỗi sẵn có và rà soát màn nhỏ 360–430 px):**
  - Topbar và danh sách cuộc họp: `2579f79`.
  - Lần mở đầu tiên không báo hết phiên: `0626372`.
  - Tên mặc định bản ghi (`Bản ghi DD-MM-YYYY HH.mm`) và câu trạng thái sau khi ghi xong: `461c306`.
  - Trang chi tiết (tách nút quay lại khỏi nút Chia sẻ), ô chọn người nói 16px đủ rộng, form công việc và khung chat màn nhỏ: `cb56b13`.
- **Việc 3 (`phone.spec.ts`, khung `390 × 844`):** `4f7896b`.

Kiểm tra local: `lint`, `format:check`, `typecheck`, `test:coverage` (596 test / 111 file đạt, 0 skipped; coverage 91,41% dòng và 85,45% nhánh, giữ ngưỡng 88/84), `build` và `gen:api` (không drift) đều đạt. E2E API + PostgreSQL thật (pipeline fake): `phone.spec.ts` và `touch-inputs.spec.ts` đạt 6/6 (3 lượt, `retries=0`); đối chứng âm tạm bỏ sửa ô chọn người nói làm `phone.spec.ts` đỏ đúng mục tiêu (`Expected >= 150, Received 88`). Ảnh trước và sau ở `390 px` nằm trong `.preview-stitch/anh-duyet/fe23-2026-12-24/` (bị Git bỏ qua). Chi tiết và giới hạn: [FE-23](../../docs/frontend/FE-23.md).
