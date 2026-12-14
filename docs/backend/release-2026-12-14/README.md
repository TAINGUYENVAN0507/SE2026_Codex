# Nghiệm thu backend ngày 14/12/2026

**Chưa đề nghị phát hành.** Ứng viên `fcee697` vượt ngưỡng p95 upload
ở cả sáu lượt 239 và 247 client. Chưa có bằng chứng chạy model thật.
Mốc công cụ nghiệm thu là `88ed285`. B phụ trách đo lại, A xác nhận giao diện và bản xuất, C xác nhận worker thật
và quyết định phát hành. [Kết quả kiểm tra mã và PostgreSQL](gates.md).

## Đo tải

| Client | Ngưỡng p95 (s) | Lượt 1 | Lượt 2 | Lượt 3 | Đạt |
|---:|---:|---:|---:|---:|---:|
| 40 | 1,5 | 1,1246 | 0,8786 | 1,1649 | 3/3 |
| 239 | 1,5 | 5,2454 | 5,1874 | 5,7580 | 0/3 |
| 247 | 2,0 | 4,3972 | 4,7562 | 6,7516 | 0/3 |

[15.780 request](raw.csv) gồm 1.578 upload, 6.312 tìm kiếm và 7.890 lượt
đọc trạng thái. Không có lỗi HTTP hoặc kết quả tìm kiếm sai theo công cụ đo.
[Ma trận](matrix.csv) ghi p95 riêng từng luồng, tính bằng giá trị thứ
`ceil(0,95 × N)` sau khi sắp tăng dần trong từng lượt. Đã tính lại từ CSV.
[Thông tin máy sinh tải](env.json) giữ các trường cần đối chiếu, bỏ đường dẫn máy cá nhân.

Mỗi lượt dùng project và volume mới, API 4 process × 20 request đồng thời,
PostgreSQL 16.15, worker pipeline giả lập. Client trên Windows gửi thẳng đến
API, WAV tổng hợp 96.044 byte. Giữ mặc định của `release_lab.measure` với
một process sinh tải ở mức 40 và 239, bốn process ở mức 247. Máy chia sẻ CPU
với pytest và các dịch vụ khác. Không suy ra năng lực triển khai độc lập
hay nguyên nhân trễ từ các lượt này. B cần lặp lại trên máy rảnh với số process
sinh tải cố định giữa các mức.

## Cách tái hiện

Từ `backend/`, dùng Python 3.12 và Docker Compose hỗ trợ `!override`.
Để trống cổng loopback 18093, 18094 và 55494. Cấp `LOAD_BASE_IMAGE` là
image nền API đã có dependency, `LOAD_API_IMAGE` là tag thử **mới** và
`LOAD_WEB_IMAGE` là image nginx chứa bản build web cùng SHA. Lượt này dùng
nền `codex1207load-api:latest`, chép lại app, scripts, alembic bằng
`release_lab.build()`. Image API và worker có ID bắt đầu bằng `0000d88f6912`.
Web dùng nền `se2026-be1209-web:local` với nginx.conf và bản Vite mới,
ID bắt đầu bằng `3a2a9f8560c6`. Các image dùng lại dependency cache cục bộ.
Chưa kiểm tra quy trình dựng toàn bộ image từ đầu.

Chạy đoạn sau bằng Python từ thư mục backend. Chọn thư mục kết quả mới
cho mỗi lần chạy để tránh ghi đè. Tệp thô không chứa tên người dùng hay nội dung họp.

```python
import os
from scripts import release_lab as lab

os.environ["PYTHONUTF8"] = "1"
lab.OUT = lab.ROOT / "reports" / "dec14"
lab.build()
for i in range(1, 4):
    for n in (40, 239, 247):
        with lab.stack() as project:
            lab.measure(project, f"r{i}c{n}", n)
```

## Kịch bản đóng gói

Từ `backend/`, chạy `python -c "from scripts.release_api import lifecycle; lifecycle()"`
và thay cả hai lần tên hàm theo bảng. Không dùng Python `-O` vì các ca kiểm tra bằng
`assert`. Mỗi ca tự dựng và dọn project riêng. Ca Chromium dùng
`python -m scripts.release_client`, cần Node 24, dependency frontend và Chromium
của Playwright.

| Mục | Hàm | Quan sát |
|---|---|---|
| 088 | `lifecycle` | Upload đến xóa mất 4,703 giây sau đăng nhập. Transcript khớp bản xuất, các URL tài nguyên trả 404 sau xóa. |
| 089 | `disabled` | API công bố tắt tóm tắt, trạng thái disabled, cả hai bản xuất giữ transcript. |
| 090 | `retry` | Khóa dòng tóm tắt gây SUMMARY_LOCK_TIMEOUT. Sau nhả khóa, lần hai thành công, transcript đã sửa còn nguyên. |
| 091 | `contested` | Client gửi hai bản sửa cùng version. Bản sau nhận 409, có một sự kiện, văn bản hiện tại và gốc cùng tham chiếu hợp lệ. |
| 092 | `playback` | Nginx trả audio/wav, 206 và đúng byte 32–127, sau cleanup trả 410. Transcript còn đọc được. |
| 093 | `release_client` | Chromium 156.0.8078.4 khóa chọn file khi giả lập lỗi cấu hình 503, tải lại nhận 7 MB, API từ chối WAV bị làm hỏng, WAV hợp lệ hiển thị tóm tắt bị tắt. |
| 095 | `restore` | Chuyển dữ liệu bằng pg_dump và tar trong bộ nhớ sang project trống cùng schema. Bản xuất, audio và lịch sử đọc được. Sau xóa, 10 bảng dữ liệu cuộc họp và khóa liên quan trống, appdata không còn tệp. Tài khoản thử vẫn tồn tại đến khi hủy project. |
| 096 | `restart` | Sau khi khởi động lại API, bản cũ nhận 409. Phiên bản đã ghi và một sự kiện sửa vẫn còn. |
| 097 | `isolation` | Hai chủ sở hữu xử lý lại tóm tắt và truy cập dữ liệu của mình. Đọc, chạy lại và xóa chéo đều nhận 404. Xóa bên đầu giữ nguyên JSON và audio bên còn lại. |

Tất cả kịch bản chạy API, PostgreSQL và tiến trình worker trong container.
Pipeline dùng dữ liệu mẫu, không đo chất lượng nhận dạng. Image worker kiểm tra
trên máy thiếu `faster_whisper`. Mục 088–089 là ca thay thế theo lịch, chưa
xác minh ASR thật và chưa quan sát lưu lượng tới nhà cung cấp khi tắt LLM.
C cần chạy lại với image model và audio được phép. A chưa xác nhận độc lập
kết quả kiểm tra giao diện và xuất dữ liệu. Không thay đổi API, migration
hay giá trị mặc định của ứng dụng.
