# 40 client có tìm kiếm, thư mục lưu trống, trên `main` sau #90 và #92 (VT-018, 2026-12-02)

Người đo: C. Mục tiêu VT-018: p95 upload ≤ 1,5 s ở 40 người dùng đồng thời.

- **Code:** `main` `abe90c8` (sau #90, #92). `env.json` ghi `7fcac10`, tức `main` cộng các commit test và tài liệu của C; `backend/app` như `abe90c8`.
- **Cấu hình:** như [`../load-40-2026-12-01/README.md`](../load-40-2026-12-01/README.md): `--search 4`, `--storage temp`, 1 process API (harness, không phải Compose), pipeline fake, Postgres 16 cục bộ, một máy 12 CPU.
- **6 lượt liên tiếp** ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), nghỉ 15 s, ngay sau 8 lượt 247 client. Load 1 phút lúc bắt đầu lượt: 0,8 đến 3,5.

## Kết quả

| Lượt | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) |
|---|---|---|---|---|
| r1 | 0,39 | 0,37 | 0,20 | 0,18 |
| r2 | 0,65 | 0,43 | 0,21 | 0,19 |
| r3 | 0,39 | 0,36 | 0,21 | 0,18 |
| r4 | 0,42 | 0,40 | 0,20 | 0,19 |
| r5 | 0,38 | 0,36 | 0,21 | 0,18 |
| r6 | 0,41 | 0,39 | 0,21 | 0,18 |

p95 lấy từ `summary.json` (khóa `create`). **6/6 lượt đạt.** 0 lỗi trong 240 upload, 960 lượt tìm kiếm, 0 kết quả sai, 0 dòng có query string.

## Kết luận cho VT-018

Gộp 16 ngày trên `main` (11-11: 6/6, 11-12: 5/6, 11-13: 12/12, 11-15: 16/16, 11-16: 12/12, 11-17: 6/6, 11-19: 6/6, 11-23: 6/6, 11-24: 6/6, 11-25: 6/6, 11-26: 5/6, 11-27: 6/6, 11-28: 6/6, 11-30: 6/6, 12-01: 6/6, 12-02: 6/6), chưa tính 4 lượt thêm ngày 11-26: **116/118 lượt đạt** p95 upload ≤ 1,5 s. Hai lượt không đạt (11-12, 11-26) vẫn chưa rõ nguyên nhân.

## Giới hạn

Một máy dùng chung, pipeline fake, client là thread Python, 6 lượt trong 4 phút. Đo bằng 1 process API; Compose nay mặc định 4 process, nên con số này là cấu hình chậm hơn.
