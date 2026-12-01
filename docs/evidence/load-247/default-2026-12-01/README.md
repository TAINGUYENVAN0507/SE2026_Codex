# 247 client: 1 và 2 process xen kẽ trên `main` sau #89, cluster Postgres cũng vừa tạo lại (AD-018, 2026-12-01)

Người đo: C. Mục tiêu AD-018: p95 upload ≤ 2,0 s ở 247 người dùng đồng thời.

Ngày 11-30, cả 16 lượt trượt mốc, kể cả bản trước #86 vốn đạt 4/4 ngày 11-28 ([`../default-2026-11-30/README.md`](../default-2026-11-30/README.md)). Khác biệt duy nhất C biết hôm đó là cluster Postgres riêng của máy đo vừa được tạo lại. Hôm nay thư mục tạm lại bị xóa, cluster lại được tạo lại bằng `initdb` mặc định lúc 12:04. C đo **đúng kịch bản ngày 11-30** để kiểm giả thuyết đó.

| Tên | Process API | `API_MAX_INFLIGHT` | Kết nối tối đa |
|---|---|---|---|
| `p1` | 1 (mặc định `API_WORKERS`) | 40 | 1 × 40 + 20 = 60 |
| `p2` | 2 | 40 | 2 × 40 + 20 = 100 |

- **Code:** `env.json` ghi `f32437b`, tức `main` `176d1c0` (sau #89) cộng hai commit của C (test và kịch bản fake mới, không chạm đường upload); `backend/app` giống hệt `main` ngày 11-30 (`72051ff`).
- **Cấu hình:** như ngày 11-30: 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, Postgres 16 cục bộ (`max_connections` 100), DB `load247` tạo mới trước lượt đầu, một máy 12 CPU. Các khóa của `env.json` giống hệt ngày 11-28 và 11-30, trừ ngày giờ và commit.
- **Thứ tự:** `p1 p2 p2 p1 p1 p2 p2 p1`, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 12:34 đến 12:42.
- **Mới hôm nay:** `run-log.txt` ghi thêm nguồn điện (`ac=1`, cắm sạc suốt buổi), power profile (`balanced`) và tần số CPU trung bình lúc bắt đầu, kết thúc mỗi lượt. Ngày 11-28 và 11-30 không ghi các giá trị này.
- Ảnh chụp `ps` trước khi đo: [`ps-before.txt`](ps-before.txt), load average 1 phút 1,8.

## Kết quả

| Lượt | p95 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu | MHz lúc bắt đầu |
|---|---|---|---|---|---|---|
| p1-1 | 2,57 | 1,69 | 1,18 | 0,50 | 1,8 | 3183 |
| p2-2 | 2,28 | 1,03 | 0,76 | 0,26 | 7,9 | 3222 |
| p2-3 | 1,79 | 0,92 | 0,66 | 0,22 | 5,0 | 3501 |
| p1-4 | 2,58 | 1,48 | 1,04 | 0,44 | 4,6 | 3500 |
| p1-5 | 2,55 | 1,51 | 1,03 | 0,43 | 3,6 | 2667 |
| p2-6 | 1,74 | 0,86 | 0,64 | 0,22 | 3,2 | 2199 |
| p2-7 | 1,75 | 0,84 | 0,63 | 0,22 | 3,3 | 2860 |
| p1-8 | 2,51 | 1,49 | 1,04 | 0,44 | 3,7 | 2794 |

p95 lấy từ `summary.json` (khóa `create`). Cả 8 lượt: 0 lỗi, 0 kết quả tìm sai, 0 dòng có query string.

| Cấu hình | p95 upload (s) | Trung bình | Đạt mốc 2,0 s | Ngày 11-30 | Ngày 11-28 |
|---|---|---|---|---|---|
| 1 process | 2,51 đến 2,58 | 2,55 | 0/4 | 0/4 (2,37 đến 4,18) | không đo |
| 2 process | 1,74 đến 2,28 | 1,89 | 3/4 | 0/4 (2,71 đến 2,96) | 4/4 (1,57 đến 1,91) |

- **Giả thuyết "cluster vừa tạo lại làm chậm" bị bác.** Hôm nay cluster cũng vừa tạo lại, cùng `backend/app`, cùng kịch bản, mà 2 process đạt 3/4. Upload trung bình phía server của 2 process là 0,63 đến 0,76 s, ngang ngày 11-28 (0,65 đến 0,68 s), không phải 1,02 đến 1,08 s như ngày 11-30.
- Lượt 2 process duy nhất trượt (`p2-2`, 2,28 s) bắt đầu ngay sau `p1-1`, lúc load 1 phút là 7,9, cao nhất buổi. Ba lượt đạt bắt đầu ở load 3,2 đến 5,0. Cùng chiều với ngày 11-27 (máy bận, 2 process 0/8), nhưng ngày 11-30 load lúc bắt đầu cũng chỉ 1,1 đến 7,8. Load average một mình không giải thích được ngày 11-30.
- Tần số CPU lúc bắt đầu dao động 2.199 đến 3.501 MHz và không đi cùng kết quả: lượt đạt nhanh nhất (`p2-6`, 1,74 s) bắt đầu ở 2.199 MHz. Đây chỉ là ảnh chụp tại một thời điểm, không phải tần số trong suốt lượt.
- 1 process vẫn chậm hơn 2 process ở cả 4 cặp, như mọi ngày từ 11-11.
- **Nguyên nhân 16 lượt trượt ngày 11-30 vẫn chưa rõ.** Từ hôm nay harness ghi nguồn điện, power profile và tần số CPU mỗi lượt để lần sau có dữ liệu so.

## Giới hạn

Một máy dùng chung (VS Code, trình duyệt chạy cùng), pipeline fake, Postgres chung máy, mỗi cấu hình 4 lượt trong 8 phút. Không đo lại được trạng thái máy của ngày 11-30.
