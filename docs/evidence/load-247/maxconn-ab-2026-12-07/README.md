# A/B `max_connections` của Postgres: 100 và 300, 247 client (AD-018, 2026-12-07)

Người đo: C.

- **Câu hỏi:** cluster Postgres của máy đo được tạo lại ngày 12-07 với `max_connections=300`, các ngày trước là 100. Cùng buổi, 247 client chỉ đạt 2/6 ([`../compose-default-2026-12-07/`](../compose-default-2026-12-07/README.md)). Giá trị 300 có làm chậm không?
- **Cách đo:** 8 lượt 247 client như `compose-default` (4 process, `API_MAX_INFLIGHT=20`, `--search 4`), thứ tự 100 300 300 100 100 300 300 100. Trước mỗi lượt, Postgres được dừng rồi khởi động lại với giá trị của lượt đó; `run-log.txt` ghi `SHOW max_connections` thật ([`run.sh`](run.sh)).
- **Code:** `env.json` ghi `8ae57b2` (`backend/app` như `13a8c8e`).
- **Thời gian:** 13:14 đến 13:24 (giờ máy, UTC+7), ngay sau 12 lượt 40 client.

| Lượt | `max_connections` | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|
| mc100-1 | 100 | 2,37 | 1,43 | 0,96 | 3,8 |
| mc300-2 | 300 | 2,15 | 1,38 | 0,95 | 9,3 |
| mc300-3 | 300 | 2,10 | 1,54 | 0,91 | 8,5 |
| mc100-4 | 100 | 2,39 | 1,52 | 0,95 | 8,1 |
| mc100-5 | 100 | 2,20 | 1,41 | 0,94 | 7,4 |
| mc300-6 | 300 | 2,12 | 1,39 | 0,94 | 10,5 |
| mc300-7 | 300 | 2,06 | 1,46 | 0,94 | 10,2 |
| mc100-8 | 100 | 2,26 | 1,63 | 1,03 | 8,6 |

0 lỗi ở cả 8 lượt.

Lượt `mc100-8` thoát với mã 1. Mã thoát theo p95 gộp upload và poll, đúng như harness ghi; lượt đó không có lỗi.

| `max_connections` | p95 upload (s) | Trung bình |
|---|---|---|
| 100 | 2,37; 2,39; 2,20; 2,26 | 2,30 |
| 300 | 2,15; 2,10; 2,12; 2,06 | 2,11 |

**300 nhanh hơn ở cả 4 cặp liền kề**, trung bình nhanh hơn 0,19 s. Giá trị 300 không làm chậm.

Cả 8 lượt đều trên mốc 2,0 s. Kể cả `mc100-1`, lượt bắt đầu ở load 3,8 với Postgres vừa khởi động lại, cũng ở mức chậm. Vậy mức chậm hôm nay không do cấu hình hay trạng thái của Postgres.

Không kết luận 300 tốt hơn 100 nói chung. Đây là 8 lượt trong 10 phút trên một máy, chênh lệch nhỏ hơn bước nhảy giữa `p4-2` và `p4-3` (khoảng 0,8 s).
