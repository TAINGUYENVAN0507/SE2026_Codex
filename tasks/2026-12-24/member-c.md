# 2026-12-24 · Member C: app Android và iOS (Đợt 26)

- **Người làm:** C (`@TAINGUYENVAN0507`), nhánh `feat/mobile-app`, PR #142.
- **Hạn:** 24/12, 23:00 cho phần app; 25/12 tổng duyệt.
- **Thiết kế:** [ADR 0007](../../docs/adr/0007-phone-app.md).

## 1. [x] App Android và iOS (FE-23)

- **Việc:** dự án Capacitor trong `mobile/`, plugin ghi âm và chọn máy chủ, trang kết nối, phần web gọi vào app.
- **Xong khi:** CI build được APK và IPA; kịch bản trong `mobile/e2e/` xanh trên máy ảo Android và iPhone.
- **Kết quả:** PR #142, merge `1da94e7`, 21/21 check xanh.

## 2. [ ] Cài lên iPhone thật (FE-23)

- **Việc:** cài lên iPhone 11 từ máy Ubuntu bằng Apple ID miễn phí, theo mục 3 của `docs/mobile.md`. TestFlight để sau: Apple duyệt tài khoản thường không kịp 26/12.
- **Xong khi:** đi hết sáu bước ở việc 1 của A trên iPhone; ghi kết quả vào `docs/evidence/mobile-2026-12-25.md`.

## 3. [ ] Đưa app vào kịch bản demo (FE-23)

- **Việc:** thêm vào `docs/demo/demo-plan.md` phần ghi âm bằng điện thoại, xem kết quả trên web.
- **Xong khi:** tổng duyệt chạy hết phần này với pipeline thật.
