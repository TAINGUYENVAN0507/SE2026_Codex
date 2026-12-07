# Kết quả tải VT-018 (40 client đồng thời)

| Loại | n | p50 (s) | p95 (s) | max (s) |
|---|---|---|---|---|
| tạo cuộc họp (upload) | 40 | 0.9639 | 1.1651 | 1.2054 |
| poll trạng thái job | 200 | 0.016 | 0.0416 | 0.0779 |
| tìm kiếm `?q=` | 160 | 0.1712 | 0.2996 | 0.4172 |
| **tất cả** | 240 | 0.0221 | **1.0653** | 1.2054 |

Mục tiêu p95 ≤ 1.5 s: upload **PASS** (p95 upload 1.1651 s); mọi request gộp upload và poll **PASS** (exit code theo số này). Lỗi: 0 . Từ lúc thả client tới khi xong: 12.13 s. Process sinh tải: 1.
Trạng thái meeting khi kết thúc: {'queued': 38, 'ready': 2}.
Máy sinh tải dùng trung bình 0.34 CPU trong pha upload (được dùng 16). Ghim CPU: server không, client không.

CPU phía server: API bên ngoài.

Tìm kiếm: 4 lượt mỗi client sau upload (wildcard `%`, `_`, `100%` và tiêu đề của client); kết quả sai: **0**. Khi có tìm kiếm, dòng upload phía server gộp cả GET `/api/v1/meetings` (histogram chỉ có nhãn route). Dòng "tất cả" chỉ gộp upload và poll.

Stack bên ngoài quản lý stdout, cơ sở dữ liệu và thư mục lưu của lượt đo.

Kết nối nằm rảnh từ lúc đăng nhập tới lúc upload: p50 0.9816 s, max 2.0637 s; 0/40 quá 5 s (timeout keep-alive mặc định của uvicorn). Lỗi upload chi tiết: `summary.json`, khóa `create_error_detail`.

## Phía server (`/metrics`, hiệu giữa lúc thả barrier và lúc mọi client xong)

| Loại | n | trung bình (s) | p50 trong khoảng (s) | p95 trong khoảng (s) | tỷ lệ ≤ 1,5 s | tỷ lệ ≤ 2,0 s |
|---|---|---|---|---|---|---|
| upload, tổng thời gian ở app | 200 | 0.3086 | 0.1 – 0.25 | 1.0 – 1.5 | 1.0 | 1.0 |
| poll, tổng thời gian ở app | 200 | 0.0111 | 0.005 – 0.01 | 0.01 – 0.025 | 1.0 | 1.0 |
| chờ admission (mọi request, không tách route) | 402 | 0.0001 | 0.0 – 0.001 | 0.0 – 0.001 | 1.0 | 1.0 |

Phía client cùng lượt, upload: tỷ lệ ≤ 1,5 s = 1.0, ≤ 2,0 s = 1.0.
Từ bucket chỉ biết quantile nằm trong khoảng; tỷ lệ dưới mốc 1,5 và 2,0 là chính xác vì đó là biên bucket.
Thời gian ở app gồm chờ admission. Client trừ server là phần ngoài app: máy sinh tải, loopback, uvicorn trước middleware.
Số request server đếm / client gửi: create 200/200, poll 200/200 (4 process API).

## Giới hạn của phép đo

- Worker chạy mỗi lúc 1 job, hàng đợi dài dần trong lúc đo; đây là độ trễ của API, không phải thông lượng pipeline.
- Pipeline là fake, audio WAV im lặng 3 giây; chưa phản ánh tải của ASR/diarize thật.
- API, worker và PostgreSQL thuộc stack được chỉ định bằng --base-url.
- Client là thread Python (1 process, 40 thread mỗi process); số phía client gồm cả thời gian chờ GIL của máy sinh tải.
- Một lần chạy, chưa lặp để lấy khoảng tin cậy. Chi tiết máy ở `env.json`, từng request ở `raw.csv`.
