# 40 client có tìm kiếm, 1 process và 4 process (mặc định Compose) xen kẽ, trên `main` sau #95 và #94 (VT-018, 2026-12-03)

Người đo: C. Mục tiêu VT-018: p95 upload ≤ 1,5 s ở 40 người dùng đồng thời.

- **Code:** `env.json` ghi `78bf560`, tức `main` `f126de2` cộng các commit test và tài liệu của C; `backend/app` như `f126de2`.
- **Cấu hình:** `--search 4`, `--storage temp`, pipeline fake, Postgres 16 cục bộ, DB `load40` tạo mới, một máy 12 CPU.
  - `p1`: 1 process API, `API_MAX_INFLIGHT=40`, như mọi lượt 40 client từ 11-10 (để nối chuỗi số liệu).
  - `p4`: 4 process API, `API_MAX_INFLIGHT=20`, như `docker-compose.yml` từ #90. Lần đầu đưa cấu hình này vào chuỗi đo 40 client hằng ngày; trước đó chỉ có một lượt kiểm 4 process ngày 11-11 ([`../../load-247/after-2026-11-11/02-check-4proc-40clients/`](../../load-247/after-2026-11-11/02-check-4proc-40clients/)).
- **12 lượt xen kẽ** `p1 p4 p4 p1` × 3, nghỉ 15 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 12:53 đến 13:00, ngay sau 6 lượt 247 client.

## Kết quả

| Lượt | Process | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|---|
| p1-1 | 1 | 0,40 | 0,37 | 0,21 | 0,18 | 4,4 |
| p4-2 | 4 | 0,24 | 0,21 | 0,07 | 0,07 | 3,0 |
| p4-3 | 4 | 0,25 | 0,23 | 0,09 | 0,08 | 2,1 |
| p1-4 | 1 | 0,64 | 0,62 | 0,21 | 0,22 | 3,6 |
| p1-5 | 1 | 0,40 | 0,36 | 0,21 | 0,18 | 3,5 |
| p4-6 | 4 | 0,29 | 0,23 | 0,09 | 0,08 | 3,3 |
| p4-7 | 4 | 0,26 | 0,24 | 0,08 | 0,08 | 3,5 |
| p1-8 | 1 | 0,49 | 0,46 | 0,21 | 0,20 | 2,4 |
| p1-9 | 1 | 0,45 | 0,42 | 0,21 | 0,19 | 1,7 |
| p4-10 | 4 | 0,25 | 0,22 | 0,08 | 0,08 | 1,4 |
| p4-11 | 4 | 0,25 | 0,20 | 0,08 | 0,08 | 1,3 |
| p1-12 | 1 | 0,45 | 0,42 | 0,21 | 0,20 | 3,3 |

p95 lấy từ `summary.json` (khóa `create`). Cả 12 lượt: 40 upload, 160 lượt tìm kiếm mỗi lượt, 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

| Cấu hình | p95 upload (s) | Đạt mốc 1,5 s |
|---|---|---|
| 1 process | 0,40 đến 0,64 | **6/6** |
| 4 process (mặc định Compose) | 0,24 đến 0,29 | **6/6** |

- **4 process nhanh hơn ở cả 6 cặp liền kề**; hai khoảng không chồng nhau. p95 tìm kiếm cũng giảm từ 0,21 s xuống 0,07 đến 0,09 s.

## Kết luận cho VT-018

Chuỗi 1 process gộp 17 ngày trên `main` (đến 12-02: 116/118; 12-03: 6/6): **122/124 lượt đạt** p95 upload ≤ 1,5 s. Hai lượt không đạt (11-12, 11-26) vẫn chưa rõ nguyên nhân. Cấu hình Compose (4 process) đạt 6/6, với p95 dưới 0,3 s.

## Giới hạn

Một máy dùng chung, pipeline fake, client là thread Python, 12 lượt trong 7 phút. Không trong container thật.
