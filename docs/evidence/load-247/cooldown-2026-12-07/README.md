# 247 client, chờ máy nghỉ trước mỗi lượt (AD-018, 2026-12-07)

Người đo: C.

- **Câu hỏi:** trong 6 lượt `compose-default` hôm nay, chỉ hai lượt đầu đạt; các lượt sau bắt đầu ở load cao hơn. Lượt chậm có do máy còn bận từ lượt trước không?
- **Cách đo:** 4 lượt 247 client như `compose-default` (4 process, `API_MAX_INFLIGHT=20`, `--search 4`). Trước mỗi lượt, chờ tới khi load 1 phút dưới 3,0, tối đa 10 phút ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)). Postgres `max_connections=100`.
- **Code:** `env.json` ghi `8ae57b2` (`backend/app` như `13a8c8e`).
- **Thời gian:** 13:26 đến 13:35 (giờ máy, UTC+7), ngay sau 5 lượt đo tranh chấp khóa.

| Lượt | Đã chờ (s) | Load lúc bắt đầu (1 / 5 / 15 phút) | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) |
|---|---|---|---|---|---|
| cool-1 | 30 | 2,9 / 8,5 / 8,5 | 2,11 | 1,53 | 0,98 |
| cool-2 | 105 | 2,9 / 7,3 / 8,1 | 2,16 | 1,62 | 0,97 |
| cool-3 | 120 | 2,9 / 6,5 / 7,7 | 2,40 | 1,55 | 1,02 |
| cool-4 | 131 | 3,0 / 6,0 / 7,5 | 2,34 | 1,54 | 0,98 |

0 lỗi.

**0/4 lượt đạt.** Chờ load 1 phút xuống dưới 3 không đưa về mức nhanh của hai lượt đầu (0,56 s phía server). Giả thuyết "lượt trước để lại load" bị bác.

Giới hạn: load 5 và 15 phút vẫn còn 6 đến 8,5. Hai phút nghỉ không đủ để laptop nguội hẳn; nhiệt độ chưa được ghi. Xem phần "Chưa thử" ở [`../compose-default-2026-12-07/README.md`](../compose-default-2026-12-07/README.md).
