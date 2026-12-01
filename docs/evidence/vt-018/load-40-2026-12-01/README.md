# 40 client có tìm kiếm, thư mục lưu trống, trên `main` sau #89 (VT-018, 2026-12-01)

Người đo: C. Mục tiêu VT-018: p95 upload ≤ 1,5 s ở 40 người dùng đồng thời.

- **Code:** `main` `176d1c0` (sau #89). `env.json` ghi `f32437b`, tức `main` cộng hai commit của C (test, kịch bản fake mới); `backend/app` như `176d1c0`.
- **Cấu hình:** như [`../load-40-2026-11-30/README.md`](../load-40-2026-11-30/README.md): `--search 4`, `--storage temp`, 1 process API, pipeline fake, Postgres 16 cục bộ (cluster tạo lại hôm nay), một máy 12 CPU.
- **6 lượt liên tiếp** ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), nghỉ 15 s, từ 12:43 đến 12:46, ngay sau 8 lượt 247 client.
  - Load average 1 phút lúc bắt đầu lượt: 2,5 đến 7,0.

## Kết quả

| Lượt | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) |
|---|---|---|---|---|
| r1 | 0,49 | 0,46 | 0,21 | 0,20 |
| r2 | 0,37 | 0,34 | 0,20 | 0,17 |
| r3 | 0,55 | 0,51 | 0,22 | 0,21 |
| r4 | 0,40 | 0,37 | 0,21 | 0,18 |
| r5 | 0,43 | 0,40 | 0,20 | 0,19 |
| r6 | 0,44 | 0,42 | 0,21 | 0,19 |

p95 lấy từ `summary.json` (khóa `create`). **6/6 lượt đạt.** 0 lỗi trong 240 upload, 960 lượt tìm kiếm, 0 kết quả sai, 0 dòng có query string.

## Kết luận cho VT-018

Gộp 15 ngày trên `main` (11-11: 6/6, 11-12: 5/6, 11-13: 12/12, 11-15: 16/16, 11-16: 12/12, 11-17: 6/6, 11-19: 6/6, 11-23: 6/6, 11-24: 6/6, 11-25: 6/6, 11-26: 5/6, 11-27: 6/6, 11-28: 6/6, 11-30: 6/6, 12-01: 6/6), chưa tính 4 lượt thêm ngày 11-26: **110/112 lượt đạt** p95 upload ≤ 1,5 s. Hai lượt không đạt (11-12, 11-26) vẫn chưa rõ nguyên nhân.

## Giới hạn

Một máy dùng chung, pipeline fake, client là thread Python, 6 lượt trong 4 phút.
