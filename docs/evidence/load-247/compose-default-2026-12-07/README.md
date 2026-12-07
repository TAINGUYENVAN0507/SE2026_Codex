# 247 client trên mặc định Compose (4 process), `main` sau #100 và #101 (AD-018, 2026-12-07)

Người đo: C. Mục tiêu AD-018: p95 upload ≤ 2,0 s ở 247 người dùng đồng thời.

- **Code:** `env.json` ghi `8ae57b2`, tức `main` `13a8c8e` cộng các commit test và tài liệu của C; `backend/app` như `13a8c8e`. #100 chỉ đổi đường ghi tóm tắt của worker và mô tả 409; đường upload không đổi.
- **Cấu hình:** như ngày 12-04 ([`../compose-default-2026-12-04/README.md`](../compose-default-2026-12-04/README.md)): 4 process, `API_MAX_INFLIGHT=20`, 4 process sinh tải, `--search 4`, thư mục lưu tạm, pipeline fake, Postgres 16 cục bộ, DB `load247`, một laptop i7-10750H (6 nhân, 12 luồng) dùng chung. Không trong container.
- **Khác các ngày trước:** thư mục tạm của máy đo bị dọn, nên cluster Postgres được tạo lại ngày 12-07 với `max_connections=300` (các ngày trước 100). Ảnh hưởng được đo riêng ở [`../maxconn-ab-2026-12-07/`](../maxconn-ab-2026-12-07/README.md): không phải nguyên nhân.
- **6 lượt liên tiếp**, nghỉ 30 s ([`run.sh`](run.sh), [`run-log.txt`](run-log.txt)), từ 12:59 đến 13:06 (giờ máy, UTC+7), ngay sau ma trận gỡ ngược. Cắm sạc, power profile `balanced`.

## Kết quả

| Lượt | p95 upload (s) | p50 upload (s) | p95 tìm kiếm (s) | Upload trung bình phía server (s) | Chờ admission trung bình (s) | Load lúc bắt đầu |
|---|---|---|---|---|---|---|
| p4-1 | 1,54 | 1,12 | 0,71 | 0,57 | 0,20 | 3,2 |
| p4-2 | 1,44 | 1,01 | 0,76 | 0,56 | 0,20 | 5,2 |
| p4-3 | **2,28** | 1,58 | 1,43 | 0,95 | 0,33 | 5,2 |
| p4-4 | **2,24** | 1,49 | 1,42 | 0,94 | 0,33 | 8,8 |
| p4-5 | **2,54** | 1,40 | 1,60 | 0,95 | 0,33 | 8,3 |
| p4-6 | **2,34** | 1,43 | 1,54 | 0,96 | 0,34 | 10,1 |

p95 lấy từ `summary.json` (khóa `create`). Cả 6 lượt: 247 upload mỗi lượt, 0 lỗi.

**2/6 lượt đạt.** Ngày 12-04: 4/6; ngày 12-03: 6/6.

- **Hai mức rõ rệt:**
  - `p4-1`, `p4-2`: upload trung bình phía server 0,56 đến 0,57 s.
  - Từ `p4-3` trở đi: 0,94 đến 0,96 s, tìm kiếm cũng chậm gấp đôi.
  - Bước nhảy nằm giữa 13:00:58 (hết `p4-2`) và 13:01:28 (bắt đầu `p4-3`). `p4-2` và `p4-3` bắt đầu ở cùng load (5,2).
- **Database không lớn dần:** sau các lượt, `load247` có đúng 247 cuộc họp và 247 job (harness tạo lại dữ liệu mỗi lượt), 10 MB.

## Ba phép thử sau đó, cùng buổi

| Phép thử | Lượt | Đạt | p95 upload (s) | Kết luận |
|---|---|---|---|---|
| `max_connections` 100 và 300 xen kẽ ABBA ABBA, khởi động lại Postgres trước mỗi lượt ([`../maxconn-ab-2026-12-07/`](../maxconn-ab-2026-12-07/README.md)) | 8 | 0/8 | 100: 2,20 đến 2,39; 300: 2,06 đến 2,15 | 300 nhanh hơn ở cả 4 cặp; giá trị 300 không làm chậm. Khởi động lại Postgres không đưa về mức nhanh |
| Chờ load 1 phút dưới 3,0 trước mỗi lượt, 30 đến 131 s ([`../cooldown-2026-12-07/`](../cooldown-2026-12-07/README.md)) | 4 | 0/4 | 2,11 đến 2,40 | Chờ load xuống không giúp |

Cả 14 lượt sau `p4-2` đều ở mức chậm (upload trung bình phía server 0,91 đến 1,03 s), dù database được tạo lại mỗi lượt và Postgres được khởi động lại 8 lần.

**Chưa xác định nguyên nhân.** Đã loại ba khả năng:
- database lớn dần;
- `max_connections`;
- load còn lại từ lượt trước.

Chưa thử: nhiệt độ CPU. Đây là laptop, và hai lượt nhanh là hai lượt đầu khi máy còn mát. Các lượt chưa ghi nhiệt độ. Lúc 13:35, khi máy nghỉ, `x86_pkg_temp` là 61 °C. Lần đo sau, C ghi nhiệt độ mỗi lượt.

Máy chạy cùng lúc trình soạn thảo (khoảng 0,5 CPU), trình duyệt (khoảng 0,3 CPU) và giao diện đồ họa (khoảng 0,4 CPU). Không tiến trình nào của phiên đo còn sót lại (đã kiểm `ps`).

## Giới hạn

Một laptop dùng chung, pipeline fake, Postgres chung máy. Không trong container thật; đo trong container Compose giao B ngày 12-07 (việc 5).
