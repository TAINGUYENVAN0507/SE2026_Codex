# Thử nghiệm vận hành 13/12

Chạy từ backend với Python 3.12 và Docker Desktop. Cần image nền của
infra/docker/api.Dockerfile (đặt LOAD_BASE_IMAGE) và image web của repo
(LOAD_WEB_IMAGE cho bài thử proxy). Lượt này dùng cache codex1207load-api:latest,
se2026-be1209-web:local và chép lại app, scripts, alembic vào image thử.
Lệnh python -m scripts.release_lab build host1 net1 host2 net2 dùng một
project ngẫu nhiên và volume mới cho từng lượt, tự dọn sau khi chạy. Mỗi lần
chạy lại chọn tên mới trong reports/dec13. Cổng loopback 18093, 18094 và 55494.

## Máy chủ sinh tải và client trong mạng Compose

40 client, WAV im lặng 96.044 byte, 4 tìm kiếm và 5 poll mỗi client.
API 4 process, inflight 20 mỗi process, PostgreSQL 16, worker giả lập.
Mỗi lượt có 40 POST, 160 GET tìm kiếm, 200 GET poll, không có lỗi.
Khoảng p95 server đều (1,0 đến 1,5] giây. Không thể trừ hai phân vị để
đo riêng trễ mạng.

| Lượt | p95 upload phía client (s) | Mốc 1,5 s |
|---|---:|---|
| Host 1 | 1,4207 | đạt |
| Mạng Compose 1 | 1,3634 | đạt |
| Host 2 | 1,5395 | trượt |
| Mạng Compose 2 | 1,1506 | đạt |

Hai cặp chênh 0,0573 và 0,3889 giây phía client. Ở host 2 p95 gộp
1,3553 giây vẫn đạt. Máy cùng chạy pytest và các stack thử khác,
nên các chênh lệch chỉ có giá trị thăm dò.
