# 247 client trên mặc định Compose (4 process), `main` sau #97 và #98 (AD-018, 2026-12-04)

Người đo: C. Mục tiêu AD-018: p95 upload ≤ 2,0 s ở 247 người dùng đồng thời.

- **Code:** `env.json` ghi `7c40330`, tức `main` `a704f48` cộng các commit test và tài liệu của C; `backend/app` như `a704f48`. #97 thêm `lock_timeout` ở đường sửa và chạy lại, và dọn thư mục ở nhánh lỗi của upload; đường upload khi thành công không đổi.
- **Cấu hình:** như ngày 12-03 ([`../compose-default-2026-12-03/README.md`](../compose-default-2026-12-03/README.md)): 4 process, `API_MAX_INFLIGHT=20`, 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, Postgres 16 cục bộ, DB `load247` tạo mới, một máy 12 CPU dùng chung. Không trong container.
- **6 lượt liên tiếp**, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 10:19 đến 10:26, ngay sau lượt đo coverage backend. Cắm sạc, power profile `balanced`.

## Kết quả

| Lượt | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu | MHz lúc bắt đầu |
|---|---|---|---|---|---|---|
| p4-1 | 1,30 | 0,74 | 0,46 | 0,16 | 1,6 | 1066 |
| p4-2 | 1,25 | 0,91 | 0,67 | 0,23 | 6,9 | 3248 |
| p4-3 | **3,59** | 2,09 | 1,05 | 0,37 | 11,8 | 3049 |
| p4-4 | 1,36 | 0,82 | 0,51 | 0,18 | 9,6 | 3003 |
| p4-5 | 1,72 | 1,03 | 0,80 | 0,28 | 7,5 | 2421 |
| p4-6 | **2,30** | 1,24 | 0,87 | 0,29 | 6,7 | 2600 |

p95 lấy từ `summary.json` (khóa `create`). Cả 6 lượt: 247 upload mỗi lượt, 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

**4/6 lượt đạt.** `p4-3` (3,59 s) và `p4-6` (2,30 s) trên mốc. Ngày 12-03 cùng cấu hình: 6/6, 1,05 đến 1,29 s.

- Thời gian nằm trong app: upload trung bình phía server 1,05 s ở `p4-3`, so với 0,46 s ở `p4-1`. Client chỉ dùng 0,7 đến 0,9 CPU.
- Load 1 phút lên tới 18 đến 19 sau các lượt `p4-2`, `p4-6` (ngày 12-03 cao nhất khoảng 13). Máy chạy cùng lúc trình soạn thảo và trình duyệt.

## A/B: có phải do #97?

Ngay sau 12 lượt 40 client, C chạy xen kẽ bản trước #97 (`0dd3158`) và bản sau (cây đã kiểm trước khi merge, giống `a704f48`), mỗi bản từ worktree riêng của nó, cùng cấu hình: [`../ab-97-2026-12-04/README.md`](../ab-97-2026-12-04/README.md).

| Bản | p95 upload (s) | Trung bình |
|---|---|---|
| Trước #97 | 1,37; 2,07; 2,06; 1,56 | 1,77 |
| Sau #97 | 1,94; 1,93; 1,60; 1,69 | 1,79 |

Mỗi bản nhanh hơn ở 2 trên 4 cặp; trung bình chênh 0,02 s. **Không thấy #97 làm chậm.** Bản trước #97 cũng có 2/4 lượt trên mốc. Cả hai bản đều chậm hơn ngày 12-03 (1,05 đến 1,29 s), nên mức chậm hôm nay do máy, không do code. Nguyên nhân cụ thể (tiến trình nào trên máy) chưa xác định.

## Giới hạn

Một máy dùng chung, pipeline fake, Postgres chung máy, 6 lượt trong 7 phút. Không trong container thật.
