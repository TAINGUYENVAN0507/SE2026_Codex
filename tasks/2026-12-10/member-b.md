# 2026-12-10 · Member B · Lease và trạng thái job

- **Nhánh** `haquang` · **Mốc trước phần worker** `b8420b6`
- **Kế hoạch** 15 commit, mục 029–043 của lịch 100 commit backend.

| STT | Xong | Task ID | Việc | Commit |
|---:|:---:|---|---|---|
| 029 | [x] | BE-08 | Khóa hàng job trước khi thu hồi lease | `35835bc` |
| 030 | [x] | BE-06, BE-08 | Cấp mã cho từng lượt claim và đối chiếu khi gia hạn lease | `3b7a8da` |
| 031 | [x] | BE-06, BE-08 | Chặn chuyển trạng thái và lên lịch retry từ claim cũ | `dd18cdf` |
| 032 | [x] | BE-08 | SIGTERM chỉ giải phóng lượt claim đang giữ lease | `9be502a` |
| 033 | [x] | BE-07, BE-08 | Kiểm quyền claim trước khi lưu transcript | `e3526e6` |
| 034 | [x] | BE-07, BE-08 | Kiểm quyền claim trước khi lưu summary và công việc | `726ff39` |
| 035 | [x] | BE-06, BE-17 | Commit trạng thái kết thúc của job và meeting cùng transaction | `41276c9` |
| 036 | [x] | BE-08, BE-17 | Xóa lỗi và lịch retry cũ khi thành công | `f63f774` |
| 037 | [x] | BE-08 | Tách session bảo trì để worker tiếp tục sau lỗi SQL | `86533aa` |
| 038 | [x] | BE-19 | Ghi loại ngoại lệ và sự kiện trong log worker | `bd288b8` |
| 039 | [x] | BE-08, BE-17 | Đối chiếu kết quả đã lưu khi lease hết lượt | `c845b2d` |
| 040 | [x] | BE-07, BE-15 | Khôi phục checkpoint bằng process thay thế | `4938207` |
| 041 | [x] | BE-08, BE-15 | Kiểm hai thứ tự bàn giao lease dưới khóa hàng PostgreSQL | `432246a` |
| 042 | [x] | BE-08, BE-19 | Thực hành tra quyền ghi và cập nhật runbook | `a2fc395` |
| 043 | [x] | G0 | Ghi kết quả ngày 10/12 | commit này |

## Kiểm tra

- Các ca PostgreSQL dùng phiên DB độc lập để xác nhận hai thứ tự tranh chấp heartbeat và reaper, ba trạng thái kết thúc, bản sửa summary và checkpoint của process thay thế.
- `python -m pytest -q -v tests/integration/test_worker_checkpoint_replacement_postgres.py tests/integration/test_worker_lease_contention_postgres.py` đạt 3 ca. `python -m pytest -q tests/integration/test_worker_lease_postgres.py -k claim_events` đạt 1 ca thực hành đối chiếu log và DB.
- `npm run typecheck` và 26 ca Vitest về cấu hình, kiểm file và lỗi upload đều đạt. Kiểm drift OpenAPI và hai chiều migration Alembic đạt.

Ruff lint và format đạt trên 204 tệp, loại thư mục tạm cũ mà Windows chặn đọc. Chạy toàn bộ suite bằng `python -m pytest -q -ra --tb=line` trên Python 3.12.13, PostgreSQL 16.15 và ffprobe thật. Mỗi nhóm dùng một database kiểm thử riêng. Các tệp tích hợp được chia thành hai nửa theo tên.

| Nhóm trong `backend/tests/` | Qua | Skip |
|---|---:|---:|
| API, contract, privacy | 267 | 0 |
| Unit | 303 | 4 |
| Integration, nửa đầu | 88 | 0 |
| Integration, nửa sau | 77 | 0 |
| Reliability | 3 | 0 |
| **Tổng** | **738** | **4** |

Bốn ca skip do PostgreSQL thử chỉ bind IPv4, Windows thiếu `sched_setaffinity` và `/proc`, và môi trường chưa cấp quyền tạo symlink.

Mở PR từ `haquang` vào `main`. Mốc kế hoạch sau hai ngày làm việc là 43 commit tính từ ngày 08/12, gồm 14 của ngày 08/12, 14 của ngày 09/12 và 15 của ngày 10/12.

[Runbook quyền giữ lease](../../docs/backend/BE-19.md#13-tra-quyền-giữ-lease-khi-worker-chạy-trùng).
