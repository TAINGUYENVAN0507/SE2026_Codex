# 40 client có tìm kiếm, 1 process và 4 process xen kẽ, trên `main` sau #97 và #98 (VT-018, 2026-12-04)

Người đo: C. Mục tiêu VT-018: p95 upload ≤ 1,5 s ở 40 người dùng đồng thời.

- **Code:** `env.json` ghi `7c40330`, tức `main` `a704f48` cộng các commit test và tài liệu của C; `backend/app` như `a704f48`.
- **Cấu hình:** như ngày 12-03 ([`../load-40-2026-12-03/README.md`](../load-40-2026-12-03/README.md)): `--search 4`, `--storage temp`, pipeline fake, Postgres 16 cục bộ, DB `load40` tạo mới, một máy 12 CPU dùng chung.
  - `p1`: 1 process API, `API_MAX_INFLIGHT=40` (chuỗi số liệu từ 11-10).
  - `p4`: 4 process API, `API_MAX_INFLIGHT=20`, như `docker-compose.yml`.
- **12 lượt xen kẽ** `p1 p4 p4 p1` × 3, nghỉ 15 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 10:26 đến 10:34, ngay sau 6 lượt 247 client. Load 1 phút lúc bắt đầu: 3,1 đến 12,6 (ngày 12-03: 1,3 đến 4,4).

## Kết quả

| Lượt | Process | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|---|
| p1-1 | 1 | 1,18 | 1,11 | 0,92 | 0,70 | 12,6 |
| p4-2 | 4 | 0,25 | 0,21 | 0,08 | 0,07 | 10,2 |
| p4-3 | 4 | 0,37 | 0,28 | 0,20 | 0,11 | 7,4 |
| p1-4 | 1 | 0,42 | 0,40 | 0,22 | 0,19 | 6,7 |
| p1-5 | 1 | 0,89 | 0,87 | 0,37 | 0,33 | 4,1 |
| p4-6 | 4 | 0,59 | 0,49 | 0,18 | 0,16 | 3,3 |
| p4-7 | 4 | 0,54 | 0,44 | 0,17 | 0,15 | 3,1 |
| p1-8 | 1 | 0,68 | 0,65 | 0,37 | 0,28 | 4,1 |
| p1-9 | 1 | 0,59 | 0,56 | 0,36 | 0,30 | 5,3 |
| p4-10 | 4 | 0,46 | 0,38 | 0,14 | 0,14 | 6,1 |
| p4-11 | 4 | 0,41 | 0,37 | 0,14 | 0,14 | 5,8 |
| p1-12 | 1 | 0,56 | 0,53 | 0,38 | 0,30 | 5,6 |

p95 lấy từ `summary.json` (khóa `create`). Cả 12 lượt: 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

| Cấu hình | p95 upload (s) | Đạt mốc 1,5 s | Ngày 12-03 |
|---|---|---|---|
| 1 process | 0,42 đến 1,18 | **6/6** | 0,40 đến 0,64 |
| 4 process (mặc định Compose) | 0,25 đến 0,59 | **6/6** | 0,24 đến 0,29 |

- **4 process nhanh hơn ở cả 6 cặp liền kề.**
- Cả hai cấu hình đều chậm hơn ngày 12-03, và lượt chậm nhất (`p1-1`, 1,18 s) là lượt có load máy cao nhất (12,6). Cùng buổi, 247 client có 2/6 lượt trên mốc (xem [`../../load-247/compose-default-2026-12-04/`](../../load-247/compose-default-2026-12-04/README.md)). #97 không đổi đường upload khi thành công; phép thử A/B tách code khỏi máy nằm ở [`../../load-247/ab-97-2026-12-04/`](../../load-247/ab-97-2026-12-04/README.md).

## Kết luận cho VT-018

Chuỗi 1 process gộp 18 ngày trên `main` (đến 12-03: 122/124; 12-04: 6/6): **128/130 lượt đạt** p95 upload ≤ 1,5 s. Hai lượt không đạt (11-12, 11-26) vẫn chưa rõ nguyên nhân.

## Giới hạn

Một máy dùng chung (trình soạn thảo, trình duyệt chạy cùng lúc), pipeline fake, client là thread Python, 12 lượt trong 8 phút. Không trong container thật.
