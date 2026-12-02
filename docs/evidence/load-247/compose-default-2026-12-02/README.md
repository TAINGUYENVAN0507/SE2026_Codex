# 247 client: cấu hình mặc định mới của Compose (4 process) xen kẽ với 2 process, trên `main` sau #90 (AD-018, 2026-12-02)

Người đo: C. Mục tiêu AD-018: p95 upload ≤ 2,0 s ở 247 người dùng đồng thời.

Từ #90 (B, merge `6d6ae10`), `docker-compose.yml` chạy API với `API_WORKERS: 4`, `API_MAX_INFLIGHT: 20`, theo quyết định của nhóm trưởng ngày 12-01. Lượt đo này kiểm cấu hình đó trên `main` sau khi merge, xen kẽ với 2 process.

| Tên | Process API | `API_MAX_INFLIGHT` | Kết nối tối đa |
|---|---|---|---|
| `p4` | 4 (mặc định mới của Compose) | 20 | 4 × 20 + 20 = 100 |
| `p2` | 2 | 40 | 2 × 40 + 20 = 100 |

- **Code:** `env.json` ghi `cb84416`, tức `main` `abe90c8` cộng các commit test và tài liệu của C; `backend/app` như `abe90c8`.
- **Cấu hình:** như ngày 12-01: harness chạy uvicorn `--workers N` giống lệnh của Compose (không chạy trong container; máy đo không có Docker daemon). 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, Postgres 16 cục bộ (`max_connections` 100, cluster tạo lại sáng nay), DB `load247` tạo mới trước lượt đầu, một máy 12 CPU.
- **Thứ tự:** `p4 p2 p2 p4 p4 p2 p2 p4`, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 14:00 đến 14:08. Cắm sạc suốt buổi, power profile `balanced`. Ảnh chụp `ps` trước khi đo: [`ps-before.txt`](ps-before.txt), load 1 phút 1,7.

## Kết quả

| Lượt | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu | MHz lúc bắt đầu |
|---|---|---|---|---|---|---|
| p4-1 | 1,20 | 0,75 | 0,48 | 0,17 | 1,6 | 1326 |
| p2-2 | 1,66 | 0,92 | 0,64 | 0,22 | 3,7 | 2429 |
| p2-3 | 1,69 | 0,87 | 0,63 | 0,22 | 3,8 | 2667 |
| p4-4 | 1,12 | 0,72 | 0,45 | 0,16 | 11,4 | 3279 |
| p4-5 | 1,17 | 0,67 | 0,45 | 0,16 | 6,8 | 1963 |
| p2-6 | 1,73 | 0,85 | 0,63 | 0,22 | 5,2 | 2201 |
| p2-7 | 1,54 | 0,99 | 0,68 | 0,24 | 4,5 | 3082 |
| p4-8 | 1,13 | 0,73 | 0,45 | 0,16 | 9,7 | 2888 |

p95 lấy từ `summary.json` (khóa `create`). Cả 8 lượt: 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

| Cấu hình | p95 upload (s) | Trung bình | Đạt mốc 2,0 s |
|---|---|---|---|
| 4 process | 1,12 đến 1,20 | 1,15 | **4/4** |
| 2 process | 1,54 đến 1,73 | 1,65 | 4/4 |

- **4 process nhanh hơn ở cả 4 cặp**, trung bình 0,50 s, hai khoảng không chồng nhau. Ba lượt 4 process bắt đầu khi load máy cao nhất buổi (6,8 đến 11,4) mà vẫn nhanh nhất.
- Cùng chiều với ngày 11-28 (4 process 1,18 đến 1,43 s, 2 process 1,57 đến 1,91 s). Gộp các ngày đã đo 4 process `API_MAX_INFLIGHT=20` xen kẽ hoặc liên tiếp: chỉ ngày 11-11 không đạt.
- Hôm nay 2 process cũng đạt 4/4, khác ngày 11-30 (0/4). Nguyên nhân ngày 11-30 vẫn chưa rõ.

## Giới hạn

Một máy dùng chung, pipeline fake, Postgres chung máy, mỗi cấu hình 4 lượt trong 8 phút. Đây là lệnh uvicorn giống Compose, **không** phải container thật; CI `compose-smoke` chỉ kiểm stack khởi động và chạy được, không đo tải.
