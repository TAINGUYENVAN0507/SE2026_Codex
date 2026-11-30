# 40 client có tìm kiếm, thư mục lưu trống, trên `main` sau #86 và #87 (VT-018, 2026-11-30)

Người đo: C. Mục tiêu VT-018: p95 upload ≤ 1,5 s ở 40 người dùng đồng thời.

- **Code:** `main` `e9e8816` (sau #86, #87). `env.json` ghi `0c9687c`, tức `main` cộng hai commit test của C; `backend/app` như `e9e8816`.
- **Cấu hình:** như [`../load-40-2026-11-28/README.md`](../load-40-2026-11-28/README.md): `--search 4`, `--storage temp`, 1 process API, pipeline fake, Postgres 16 cục bộ (cluster tạo lại hôm nay), một máy 12 CPU.
- **6 lượt liên tiếp** ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), nghỉ 15 s, từ 13:02 đến 13:06, ngay sau 16 lượt 247 client.
  - Load average 1 phút lúc bắt đầu lượt: 3,9 đến 6,0.

## Kết quả

| Lượt | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) |
|---|---|---|---|---|
| r1 | 0,53 | 0,51 | 0,32 | 0,26 |
| r2 | 0,61 | 0,59 | 0,32 | 0,28 |
| r3 | 0,54 | 0,50 | 0,31 | 0,25 |
| r4 | 0,60 | 0,58 | 0,37 | 0,30 |
| r5 | 0,63 | 0,62 | 0,30 | 0,27 |
| r6 | 0,49 | 0,47 | 0,31 | 0,25 |

p95 lấy từ `summary.json` (khóa `create`). **6/6 lượt đạt.** 0 lỗi trong 240 upload, 960 lượt tìm kiếm, 0 kết quả sai, 0 dòng có query string.

- Nhanh hơn ngày 11-28 (0,62 đến 0,73 s), trong khi 247 client cùng buổi chậm hơn khoảng 1 s.

## Kết luận cho VT-018

Gộp 14 ngày trên `main` (11-11: 6/6, 11-12: 5/6, 11-13: 12/12, 11-15: 16/16, 11-16: 12/12, 11-17: 6/6, 11-19: 6/6, 11-23: 6/6, 11-24: 6/6, 11-25: 6/6, 11-26: 5/6, 11-27: 6/6, 11-28: 6/6, 11-30: 6/6), chưa tính 4 lượt thêm ngày 11-26: **104/106 lượt đạt** p95 upload ≤ 1,5 s. Hai lượt không đạt (11-12, 11-26) vẫn chưa rõ nguyên nhân.

## Giới hạn

Một máy dùng chung, pipeline fake, client là thread Python, 6 lượt trong 4 phút.
