# Bổ sung FE — 20/12/2026

Theo yêu cầu người phụ trách FE, triển khai 19 mục từ audit trên main 7bfb48e. Các probe đỏ ban đầu và 452 test baseline lưu ngoài repo tại SE-local/fe-audit-20261220. Không tự push/merge.

## 01. fix(frontend): preserve transcript edit versions across refreshes (FE-10)

Giữ version lúc mở editor để dữ liệu cache mới không âm thầm cho ghi đè. EditVersionSnapshot tái hiện cache đổi trong lúc sửa; probe A13-segment đỏ trước sửa.

Kiểm tra: src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.
