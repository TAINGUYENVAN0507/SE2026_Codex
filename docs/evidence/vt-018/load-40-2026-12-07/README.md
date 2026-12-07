# 40 client có tìm kiếm, 1 process và 4 process xen kẽ, trên `main` sau #100 và #101 (VT-018, 2026-12-07)

Người đo: C. Mục tiêu VT-018: p95 upload ≤ 1,5 s ở 40 người dùng đồng thời.

- **Code:** `env.json` ghi `8ae57b2`, tức `main` `13a8c8e` cộng các commit test và tài liệu của C; `backend/app` như `13a8c8e`. #100 chỉ đổi đường ghi tóm tắt của worker và mô tả 409; đường upload không đổi.
- **Cấu hình:** như ngày 12-04 ([`../load-40-2026-12-04/README.md`](../load-40-2026-12-04/README.md)): `--search 4`, `--storage temp`, pipeline fake, Postgres 16 cục bộ, DB `load40`, một máy 12 CPU dùng chung.
  - `p1`: 1 process API, `API_MAX_INFLIGHT=40` (chuỗi số liệu từ 11-10).
  - `p4`: 4 process API, `API_MAX_INFLIGHT=20`, như `docker-compose.yml`.
- **Khác các ngày trước:** thư mục tạm của máy đo bị dọn, nên cluster Postgres được tạo lại ngày 12-07 với `max_connections=300` (các ngày trước 100). Ảnh hưởng của giá trị này được đo riêng ở 247 client: [`../../load-247/maxconn-ab-2026-12-07/README.md`](../../load-247/maxconn-ab-2026-12-07/README.md).
- **12 lượt xen kẽ** `p1 p4 p4 p1` × 3, nghỉ 15 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 13:06 đến 13:14 (giờ máy, UTC+7), ngay sau 6 lượt 247 client. Load 1 phút lúc bắt đầu: 4,1 đến 11,2.

## Kết quả

| Lượt | Process | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|---|
| p1-1 | 1 | 0,53 | 0,50 | 0,22 | 0,21 | 11,2 |
| p4-2 | 4 | 0,26 | 0,23 | 0,08 | 0,08 | 8,3 |
| p4-3 | 4 | 0,42 | 0,39 | 0,15 | 0,15 | 5,1 |
| p1-4 | 1 | 0,66 | 0,64 | 0,37 | 0,32 | 6,0 |
| p1-5 | 1 | 0,54 | 0,50 | 0,39 | 0,29 | 4,2 |
| p4-6 | 4 | 0,48 | 0,35 | 0,14 | 0,14 | 4,5 |
| p4-7 | 4 | 0,42 | 0,38 | 0,15 | 0,15 | 4,1 |
| p1-8 | 1 | 0,59 | 0,57 | 0,34 | 0,29 | 5,2 |
| p1-9 | 1 | 0,58 | 0,56 | 0,33 | 0,28 | 4,8 |
| p4-10 | 4 | 0,46 | 0,42 | 0,15 | 0,15 | 4,6 |
| p4-11 | 4 | 0,40 | 0,35 | 0,17 | 0,14 | 4,9 |
| p1-12 | 1 | 0,62 | 0,60 | 0,33 | 0,28 | 4,8 |

p95 lấy từ `summary.json` (khóa `create`). Cả 12 lượt: 0 lỗi.

| Cấu hình | p95 upload (s) | Đạt mốc 1,5 s | Ngày 12-04 |
|---|---|---|---|
| 1 process | 0,53 đến 0,66 | **6/6** | 0,42 đến 1,18 |
| 4 process (mặc định Compose) | 0,26 đến 0,48 | **6/6** | 0,25 đến 0,59 |

- **4 process nhanh hơn ở cả 6 cặp liền kề**, như 12-03 và 12-04.
- Khoảng dao động hẹp hơn 12-04: không lượt nào trên 0,7 s.

## Kết luận cho VT-018

Chuỗi 1 process gộp 19 ngày trên `main` (đến 12-04: 128/130; 12-07: 6/6): **134/136 lượt đạt** p95 upload ≤ 1,5 s. Hai lượt không đạt (11-12, 11-26) vẫn chưa rõ nguyên nhân.

## Giới hạn

Một máy dùng chung (trình soạn thảo, trình duyệt chạy cùng lúc), pipeline fake, Postgres chung máy. Không trong container thật.
