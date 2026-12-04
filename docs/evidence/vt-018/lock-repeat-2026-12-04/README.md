# VT-018 · Chạy lại 20 lượt test hai kết nối của #97 trên Linux (2026-12-04)

Người chạy: C. B đã chạy 20 lượt trên Windows ngày 12-03 (`docs/backend/measurements-2026-12-03/lock-repeat.json`: 180 passed, 8,2 đến 10,1 s mỗi lượt). Lượt này kiểm độc lập trên máy khác và hệ điều hành khác, sau khi #97 vào `main`.

- **Code:** `main` `a704f48` cộng các commit test và tài liệu của C (`backend/app` như `a704f48`).
- **Máy:** Linux, PostgreSQL 16 cục bộ, DB `c_test`, `backend/appdata` tạm cất đi.
- **Test:** đúng 5 test B liệt kê trong `lock-repeat.json` (gồm tham số hóa: 9 ca mỗi lượt). Không retry. Lệnh: [`run.sh`](run.sh). Kết quả từng lượt: [`runs.txt`](runs.txt).
- Chạy sau khi đo tải xong, không có tải khác của C cùng lúc. Load 1 phút 2,8 đến 4,6.

## Kết quả

**20/20 lượt đạt, 180 passed, 0 failed.** Mỗi lượt pytest 14,4 đến 16,6 s (tính cả khởi động `uv run`: 15,7 đến 18,9 s).

Chậm hơn số của B (8,2 đến 10,1 s) chủ yếu vì máy này dùng chung và mỗi lượt khởi động lại pytest; không so trực tiếp được.

## Giới hạn

20 lượt chỉ cho thấy test không flaky trong điều kiện này. Mutant bỏ `lock_timeout` vẫn làm các test này treo thay vì fail (xem [`../mutation-2026-12-04/README.md`](../mutation-2026-12-04/README.md)); việc 3 của B ngày 12-04.
