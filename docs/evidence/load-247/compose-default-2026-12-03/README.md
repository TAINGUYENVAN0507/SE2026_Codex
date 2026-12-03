# 247 client trên mặc định Compose (4 process), `main` sau #95 và #94 (AD-018, 2026-12-03)

Người đo: C. Mục tiêu AD-018: p95 upload ≤ 2,0 s ở 247 người dùng đồng thời.

#95 thêm khóa hàng cuộc họp (`SELECT ... FOR UPDATE`) ở `PATCH` đoạn thoại, người nói và `POST /jobs`, và `latest_job_status` trong danh sách cuộc họp. Lượt đo này kiểm rằng mặc định Compose vẫn đạt sau các thay đổi đó, lặp lại cấu hình `p4` của ngày 12-02. Harness chỉ upload, poll và tìm kiếm, nên không chạm đường có khóa; danh sách cuộc họp (`GET /meetings?q=`) thì có.

- **Code:** `env.json` ghi `78bf560`, tức `main` `f126de2` cộng các commit test và tài liệu của C; `backend/app` như `f126de2`.
- **Cấu hình:** 4 process API, `API_MAX_INFLIGHT=20` (4 × 20 + 20 = 100 kết nối), như `docker-compose.yml`. Harness chạy uvicorn `--workers 4` giống lệnh của Compose, **không** trong container (máy đo không có Docker daemon; container thật chạy 4 process được kiểm ở [`../compose-container-2026-12-03/`](../compose-container-2026-12-03/README.md)). 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, Postgres 16 cục bộ (`max_connections` 100, cluster tạo lại sáng nay), DB `load247` tạo mới trước lượt đầu, một máy 12 CPU.
- **6 lượt liên tiếp**, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 12:47 đến 12:53, ngay sau lượt đo coverage backend. Cắm sạc, power profile `balanced`.

## Kết quả

| Lượt | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu | MHz lúc bắt đầu |
|---|---|---|---|---|---|---|
| p4-1 | 1,20 | 0,80 | 0,51 | 0,18 | 1,6 | 1084 |
| p4-2 | 1,12 | 0,76 | 0,55 | 0,19 | 4,5 | 3050 |
| p4-3 | 1,18 | 0,75 | 0,50 | 0,17 | 8,3 | 2825 |
| p4-4 | 1,29 | 0,74 | 0,45 | 0,16 | 5,5 | 2900 |
| p4-5 | 1,05 | 0,70 | 0,45 | 0,16 | 8,7 | 2432 |
| p4-6 | 1,12 | 0,73 | 0,45 | 0,16 | 5,3 | 2892 |

p95 lấy từ `summary.json` (khóa `create`). Cả 6 lượt: 247 upload mỗi lượt, 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

**6/6 lượt đạt**, p95 upload 1,05 đến 1,29 s (ngày 12-02, 4 lượt cùng cấu hình: 1,12 đến 1,20 s). Không thấy chậm đi sau #95.

## Giới hạn

Một máy dùng chung, pipeline fake, Postgres chung máy, 6 lượt trong 6 phút. Không trong container thật. Hôm nay không chạy 2 process, nên không có cặp so sánh; so sánh 4/2 process là của ngày 12-02.
