# 20 bản sửa song song trên một cuộc họp, chạy lại 5 lượt trên Linux (RE-018, BE-16, 2026-12-07)

Người đo: C. Script của B: `backend/scripts/measure_segment_contention.py` (#100 việc 6).

- **Cách đo của script:**
  - tạo một user, một cuộc họp, 20 đoạn trên database PostgreSQL 16 trống;
  - khởi động 4 process Uvicorn (`API_MAX_INFLIGHT=20`, pool 20 mỗi process, `DB_LOCK_TIMEOUT_MS=5000`);
  - thả cùng lúc 20 `PATCH`, mỗi request sửa một đoạn khác nhau;
  - mọi request đều khóa hàng cuộc họp, nên phải xếp hàng.
- **Lượt của B** (`docs/backend/measurements-2026-12-04/`) chạy trên Windows, có một lượt trong container. Lần này chạy trên Linux.
- **Code:** `main` `13a8c8e` cộng các commit test và tài liệu của C; `backend/app` như `13a8c8e`.
- **5 lượt**, mỗi lượt một database mới `contention1` đến `contention5`, nghỉ 10 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)).
- **Thời gian:** 13:24 đến 13:26 (giờ máy, UTC+7), ngay sau 8 lượt 247 client. Load 1 phút lúc bắt đầu: 10,3 giảm dần còn 5,2.
- **Máy:** 12 CPU dùng chung, Python 3.12.3, PostgreSQL 16.15, `max_connections=100`.

## Kết quả

| Lượt | 200 / 409 / 503 / 500 | p50 (ms) | p95 (ms) | SQL lấy khóa lâu nhất (ms) | Chờ khóa dài nhất quan sát được (ms) | `edit_events` | Mọi đoạn version 2 | Process API trả lời |
|---|---|---|---|---|---|---|---|---|
| run-1 | 20 / 0 / 0 / 0 | 543 | 906 | 653 | 649 | 20 | có | 4 |
| run-2 | 20 / 0 / 0 / 0 | 550 | 938 | 698 | 694 | 20 | có | 4 |
| run-3 | 20 / 0 / 0 / 0 | 570 | 801 | 431 | 427 | 20 | có | 4 |
| run-4 | 20 / 0 / 0 / 0 | 582 | 811 | 439 | 436 | 20 | có | 4 |
| run-5 | 20 / 0 / 0 / 0 | 569 | 773 | 403 | 400 | 20 | có | 4 |
| B, 12-04, lượt có lấy mẫu | 20 / 0 / 0 / 0 | 480 | 580 | 206 | 203 | 20 | có | 4 |

- p50, p95: nearest-rank trên 20 request, như script của B.
- "Chờ khóa dài nhất quan sát được" lấy mẫu `pg_stat_activity` cách ít nhất 2 ms, nên là cận dưới.

## Đọc kết quả

- **Đúng chức năng ở cả 5 lượt:** 100/100 request trả 200, 0 lỗi 500, 0 lỗi 503. Mỗi request có đúng một `edit_events`, mọi đoạn lên version 2.
- **Chờ khóa xa giới hạn:** lâu nhất 698 ms, so với `DB_LOCK_TIMEOUT_MS` 5000 ms, nên không request nào gần 503.
- **Chậm hơn lượt của B:** p95 773 đến 938 ms, so với 580 ms. Chờ khóa dài nhất cũng gấp 2 đến 3,4 lần.
  - Hai lượt đầu chậm nhất và có load máy cao nhất (10,3 và 8,3, ngay sau 247 client).
  - Ba lượt sau load thấp hơn (6,8 đến 5,2) và nhanh hơn.
  - Máy và hệ điều hành khác lượt của B, nên không so sánh hiệu năng giữa hai bên.
- Đây là kiểm tra chức năng dưới tranh chấp. Không phải benchmark, và không suy ra ngưỡng SLO.

## Giới hạn

- Chỉ có `PATCH` đoạn. Phép đo cho `PUT /summary` và `PATCH` công việc được giao B ngày 12-07 (việc 6).
- Không chạy worker cùng lúc.
- Một máy dùng chung.
