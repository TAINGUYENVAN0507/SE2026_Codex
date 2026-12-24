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

## 2. [ ] Sửa giao diện màn nhỏ tìm thấy ở việc 1 (FE-23)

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

## 3. [ ] Test trình duyệt ở cỡ điện thoại (FE-23)

- **Việc:** thêm `frontend/e2e/flows/phone.spec.ts`, khung 390 x 844. Ở mỗi trang (danh sách, tạo cuộc họp, chi tiết, nhóm, chat, cài đặt): không có cuộn ngang, các nút chính bấm được.
- **Xong khi:** test nằm trong kịch bản `slow` của `playwright.config.ts` và xanh trên CI. Bỏ một chỗ sửa ở việc 2 thì test phải đỏ.
- **Message:** `test(frontend): check every page at phone width (FE-23)`
