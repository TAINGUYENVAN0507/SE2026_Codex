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


## Tìm kiếm sau upload

Chạy python -m scripts.release_lab cold247 plain247. Mỗi lượt dùng 247
client trên host, 4 process sinh tải, 5 poll mỗi client. So lượt đầu trên
hai volume mới. Lấy các mẫu docker stats có timestamp trong cửa sổ upload,
100% tương ứng một CPU. Kết nối đếm từ pg_stat_activity cách khoảng 50 ms,
loại kết nối quan sát nhưng trừ nó khi tính số còn trống trong 100 slot.
Đây là cực trị quan sát được. Không suy ra quan hệ nhân quả từ một cặp.

| Lượt | p95 POST (s) | GET tìm kiếm | Sai | Lỗi | POST 503 | CPU API (%) | Kết nối tối đa | Còn trống |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| cold247 | 5.142 | 988 | 0 | 0 | 0 | 1377.42, 1356.93 | 82 | 17 |
| plain247 | 6.1495 | 0 | 0 | 0 | 0 | 1312.72, 1136.44 | 76 | 23 |


## Lượt đầu và lượt sau warm-up

Đối số cold247 tự chạy hai lần liên tiếp trên cùng stack. Sau khi đăng nhập,
lượt đầu có p95 upload 5,1420 giây. Lượt tiếp theo có p95 5,4009 giây.
Mỗi lượt có 247 upload, 988 tìm kiếm và 1.235 poll, không có lỗi.
DB và hàng đợi giữ lại công việc từ lần đầu. Đây là ảnh hưởng tổng hợp của
cache và tải tồn, không tách riêng chi phí khởi động. Kết thúc context
stack sẽ xóa các volume thử. Dùng tên cold247 mới có hậu tố để chạy lại.


## Chi phí theo kích thước

Gọi scripts.profile_post_meetings.compare_probes với engine PostgreSQL 16
đã migrate riêng, thư mục tạm và repeats=10 trên host. WAV mono PCM 16 bit,
3 giây, thay đổi tần số lấy mẫu. Trung vị mili giây cho mỗi yêu cầu có
ffprobe thật. Hash tính các lần update SHA-256, ghi tính save_upload,
commit cộng thời gian của các lần Session.commit trong cùng yêu cầu.

| Hz | Byte | Hash | Ghi | Probe | Commit |
|---:|---:|---:|---:|---:|---:|
| 8000 | 48044 | 0.0461 | 2.32995 | 62.8618 | 3.39915 |
| 16000 | 96044 | 0.08095 | 2.3555 | 69.70975 | 3.7537 |
| 48000 | 288044 | 0.23965 | 3.272 | 92.6189 | 4.84315 |


## Giới hạn admission

Chạy python -m scripts.release_lab cold247 cap247 với tên mới.
Lần lượt 20 và 12 request trong mỗi process. Với 4 process và dự phòng 20,
ngân sách lý thuyết là 100 và 68. Số kết nối quan sát còn gồm worker,
pool nhàn rỗi và truy vấn theo dõi. Xem cả [các mẫu](samples.json).

| Lượt | p95 POST (s) | GET tìm kiếm | Sai | Lỗi | POST 503 | CPU API (%) | Kết nối tối đa | Còn trống |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| cold247 | 5.142 | 988 | 0 | 0 | 0 | 1377.42, 1356.93 | 82 | 17 |
| cap247 | 10.7032 | 988 | 0 | 0 | 0 | 984.26, 1188.43, 1333.85, 684.6 | 48 | 51 |


## Poll riêng trong lúc upload

Hàm polling trong scripts.release_scenarios tạo một job giả lập slow,
đợi running và dùng client đăng nhập riêng để poll mỗi 50 ms sau phản hồi.
Trong cửa sổ 40 upload có 7 poll thành công, p95 0.3627 giây,
0 lỗi. Upload p95 1.3203 giây, 0 lỗi.
Không cộng các poll độc lập vào số mẫu upload.


## Tách chi phí commit và probe

Cùng thí nghiệm PostgreSQL ở trên, xen kẽ thứ tự thật và cố định trong
10 cặp cho mỗi kích thước. Probe cố định trả đúng thời lượng và sample rate.
Trung vị mili giây cho một upload tuần tự trên host.

| Byte | Probe cố định | Commit với probe cố định | Probe thật | Commit với probe thật |
|---:|---:|---:|---:|---:|
| 48044 | 0.00735 | 3.48545 | 62.8618 | 3.39915 |
| 96044 | 0.00645 | 3.9376 | 69.70975 | 3.7537 |
| 288044 | 0.00685 | 4.6882 | 92.6189 | 4.84315 |

Probe thật chiếm nhiều thời gian hơn commit trong phép đo tuần tự.
Mẫu này không giải thích được mức chờ admission ở 247 client. Dùng phương án
đối chứng 079 của lịch, giữ nguyên kiểm tra audio và cấu hình sản phẩm.


## Sau quá tải

Hàm recovery đặt inflight 10, hàng đợi chờ tối đa 1 giây.
247 client có 166 upload nhận 503. Trở về 40 client
trên cùng stack, p95 0.9133 giây và không có lỗi.
Endpoint ready thành công. Có 82 lần lấy kết nối trong cửa sổ sau.
Worker hoàn thành thêm 1 job trong 5 giây.


## Kiểm tra secret

Gitleaks 8.24.3 chạy cục bộ từ image ghim theo digest. Mẫu token
tổng hợp trong thư mục tạm cho mã thoát 1, có REDACTED và không có
giá trị ban đầu trong đầu ra. Chế độ git đã quét 13 commit đầu trước
khi thêm workflow. GitHub Actions chưa chạy trên PR.


## Ngắt PostgreSQL

Hàm interruption đợi job slow chạy, dừng container DB riêng trong 4 giây
rồi khởi động lại. Job đầu succeeded ở attempt 2. Job tiếp theo succeeded
ở attempt 1. Đã đối chiếu số lần chạy qua bảng jobs.


## Riêng tư khi gửi lại

Hàm privacy gửi WAV tổng hợp qua web với consent sai (422), gửi lại
cùng khóa với consent đúng (201) và đợi job succeeded. Số lần khớp
tiêu đề canary trong log web, API, worker lần lượt là 0, 0, 0.
Để chạy từng hàm từ backend, ví dụ
python -c "from scripts.release_scenarios import privacy; print(privacy())".
Các hàm chỉ dùng stack tạm do release_lab tạo.


## Xóa lịch sử trên PostgreSQL

Ca test_erase_long_history tạo 100 cuộc họp với 100 job và 100 khóa
idempotency của một tài khoản, thêm một cuộc họp của chủ khác.
Đo từ lúc gửi DELETE đến phản hồi 204, đếm câu SQL qua before_cursor_execute.

ERASURE meetings=100 elapsed_s=5.8623 queries=2007 remaining=0

Không còn thư mục audio hay artifacts của tài khoản bị xóa. Dữ liệu,
khóa và thư mục của chủ đối chứng còn nguyên. Đây là một lần đo cục bộ.

## Giới hạn đã kiểm tra

- 40 client với 4 GET tìm kiếm và 5 poll mỗi người đạt 3/4 lượt.
  Có thể dùng để thử nghiệm, chưa bảo đảm luôn đạt 1,5 giây.
- 247 client vượt 2,0 giây trong cả bốn cấu hình đã thử, kể cả khi
  bỏ tìm kiếm. Giảm inflight từ 20 xuống 12 để lại nhiều kết nối hơn
  nhưng chưa cải thiện p95 trong lượt này. Không tăng ngân sách DB.
- p95 chờ admission ở cold247 trong khoảng (2,5 đến 3] giây,
  p95 lấy kết nối trong khoảng (0,1 đến 0,5] giây. Các histogram
  bao gồm cả request khác trong cửa sổ upload. Không cộng các p95.
- Dùng [mẫu tài nguyên](resources.csv) để đối chiếu CPU, RAM và số lần
  khởi động lại theo thời gian. Lượt thiếu mẫu trong cửa sổ như host2
  không có dòng tương ứng. Thời điểm là lúc lấy xong docker stats.
  Image API và worker sha256:a27003bad2629826f6536a6968eef09cff08d15f3e4b985ad38dc9ab04ef1b4e, PostgreSQL sha256:f9a7b9ebf6f56201f949db745e47bc423c0f0f8294bafe991cc10bf74b029657.
- Thử nghiệm dùng worker giả lập, không đánh giá model thật. Các lượt
  thử khác dùng chung máy, đặc biệt cap247 trùng một phần với bài thử
  quá tải riêng. Cần chạy lặp trên máy rảnh để kết luận về nút thắt.
  Giữ mặc định của Compose.
