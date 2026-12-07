# Kết quả tải VT-018 (247 client đồng thời)

| Loại | n | p50 (s) | p95 (s) | max (s) |
|---|---|---|---|---|
| tạo cuộc họp (upload) | 247 | 2.8104 | 4.2575 | 4.9353 |
| poll trạng thái job | 1235 | 0.0263 | 0.0692 | 0.7468 |
| tìm kiếm `?q=` | 988 | 0.9857 | 2.8537 | 3.3 |
| **tất cả** | 1482 | 0.0315 | **3.3351** | 4.9353 |

Mục tiêu p95 ≤ 1.5 s: upload **FAIL** (p95 upload 4.2575 s); mọi request gộp upload và poll **FAIL** (exit code theo số này). Lỗi: 0 . Từ lúc thả client tới khi xong: 19.01 s. Process sinh tải: 4.
Trạng thái meeting khi kết thúc: {'queued': 100}.
Máy sinh tải dùng trung bình 0.48 CPU trong pha upload (được dùng 16). Ghim CPU: server không, client không.

CPU phía server: API bên ngoài.

Tìm kiếm: 4 lượt mỗi client sau upload (wildcard `%`, `_`, `100%` và tiêu đề của client); kết quả sai: **0**. Khi có tìm kiếm, dòng upload phía server gộp cả GET `/api/v1/meetings` (histogram chỉ có nhãn route). Dòng "tất cả" chỉ gộp upload và poll.

Stack bên ngoài quản lý stdout, cơ sở dữ liệu và thư mục lưu của lượt đo.

Kết nối nằm rảnh từ lúc đăng nhập tới lúc upload: p50 6.1771 s, max 12.2224 s; 146/247 quá 5 s (timeout keep-alive mặc định của uvicorn). Lỗi upload chi tiết: `summary.json`, khóa `create_error_detail`.

## Phía server (`/metrics`, hiệu giữa lúc thả barrier và lúc mọi client xong)

| Loại | n | trung bình (s) | p50 trong khoảng (s) | p95 trong khoảng (s) | tỷ lệ ≤ 1,5 s | tỷ lệ ≤ 2,0 s |
|---|---|---|---|---|---|---|
| upload, tổng thời gian ở app | 1235 | 1.3899 | 1.0 – 1.5 | 2.5 – 3.0 | 0.7028 | 0.7717 |
| poll, tổng thời gian ở app | 1235 | 0.0239 | 0.01 – 0.025 | 0.05 – 0.1 | 1.0 | 1.0 |
| chờ admission (mọi request, không tách route) | 2473 | 0.4776 | 0.0 – 0.001 | 2.0 – 2.5 | 0.9082 | 0.9499 |

Phía client cùng lượt, upload: tỷ lệ ≤ 1,5 s = 0.1457, ≤ 2,0 s = 0.3279.
Từ bucket chỉ biết quantile nằm trong khoảng; tỷ lệ dưới mốc 1,5 và 2,0 là chính xác vì đó là biên bucket.
Thời gian ở app gồm chờ admission. Client trừ server là phần ngoài app: máy sinh tải, loopback, uvicorn trước middleware.
Số request server đếm / client gửi: create 1235/1235, poll 1235/1235 (4 process API).

## Giới hạn của phép đo

- Worker chạy mỗi lúc 1 job, hàng đợi dài dần trong lúc đo; đây là độ trễ của API, không phải thông lượng pipeline.
- Pipeline là fake, audio WAV im lặng 3 giây; chưa phản ánh tải của ASR/diarize thật.
- API, worker và PostgreSQL thuộc stack được chỉ định bằng --base-url.
- Client là thread Python (4 process, 62 thread mỗi process); số phía client gồm cả thời gian chờ GIL của máy sinh tải.
- Một lần chạy, chưa lặp để lấy khoảng tin cậy. Chi tiết máy ở `env.json`, từng request ở `raw.csv`.
