# 247 client: 1 process (mặc định) và 2 process xen kẽ trên `main` sau #86, #87 (AD-018, 2026-11-30)

Người đo: C. Mục tiêu AD-018: p95 upload ≤ 2,0 s ở 247 người dùng đồng thời.

| Tên | Process API | `API_MAX_INFLIGHT` | Kết nối tối đa |
|---|---|---|---|
| `p1` | 1 (mặc định `API_WORKERS`) | 40 | 1 × 40 + 20 = 60 |
| `p2` | 2 | 40 | 2 × 40 + 20 = 100 |

- **Code:** `env.json` ghi `0c9687c`, tức `main` `e9e8816` (sau #86, #87) cộng hai commit test của C; `backend/app` như `e9e8816`.
- **Cấu hình:** 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, Postgres 16 cục bộ (`max_connections` 100), một máy 12 CPU. Cluster Postgres riêng của máy đo **được tạo lại hôm nay** bằng `initdb` mặc định (thư mục tạm cũ đã bị xóa); DB `load247` tạo mới trước lượt đầu.
- **Thứ tự:** `p1 p2 p2 p1 p1 p2 p2 p1`, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 12:41 đến 12:50. Ảnh chụp `ps` trước khi đo: [`ps-before.txt`](ps-before.txt), load average 1 phút 1,2.

## Kết quả

| Lượt | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|
| p1-1 | 2,37 | 1,88 | 1,20 | 0,51 | 1,1 |
| p2-2 | 2,86 | 1,50 | 1,08 | 0,37 | 2,7 |
| p2-3 | 2,96 | 1,49 | 1,06 | 0,36 | 5,6 |
| p1-4 | 3,40 | 2,38 | 1,61 | 0,68 | 6,3 |
| p1-5 | 4,18 | 2,49 | 1,69 | 0,72 | 6,5 |
| p2-6 | 2,83 | 1,50 | 1,04 | 0,36 | 7,8 |
| p2-7 | 2,71 | 1,39 | 1,02 | 0,35 | 7,0 |
| p1-8 | 3,68 | 2,24 | 1,65 | 0,69 | 7,1 |

p95 lấy từ `summary.json` (khóa `create`). Cả 8 lượt: 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

| Cấu hình | p95 upload (s) | Trung bình | Đạt mốc 2,0 s |
|---|---|---|---|
| 1 process | 2,37 đến 4,18 | 3,41 | 0/4 |
| 2 process | 2,71 đến 2,96 | 2,84 | 0/4 |

- **Cả 8 lượt trượt mốc**, kể cả 2 process, cấu hình đạt 4/4 ngày 11-28 (1,57 đến 1,91 s). Upload trung bình phía server của 2 process là 1,02 đến 1,08 s, ngày 11-28 là 0,65 đến 0,68 s.
- Để biết phần chậm có do #86 không, C chạy thêm bản trước #86 xen kẽ với `main`: [`../pre86-2026-11-30/README.md`](../pre86-2026-11-30/README.md). Bản trước #86 cũng trượt cả 4 lượt.
- 1 process vẫn chậm hơn 2 process ở cả 4 cặp, như các ngày trước.

## Giới hạn

Một máy dùng chung, pipeline fake, Postgres chung máy, mỗi cấu hình 4 lượt trong 9 phút.
