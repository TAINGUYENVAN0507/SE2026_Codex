# 2026-12-08 · Member B · Xóa dữ liệu và retention

- **Nhánh:** `haquang` · **Mốc đầu ngày:** `6b99319`
- **Số commit:** 14, gồm 13 thay đổi hoặc bằng chứng và commit tổng kết này. Lịch làm việc lấy theo kế hoạch ngày 08/12.
- **Phạm vi:** `backend/app/services/{storage,erasure,retention}`, upload cleanup, worker, CLI và bộ test tương ứng.

| STT | Xong | Task ID | Việc | Commit | Kết quả kiểm tra |
|---:|:---:|---|---|---|---|
| 1 | [x] | BE-18 | Báo lỗi xóa tệp và giữ phản hồi upload ban đầu | `49925af` | 23 ca storage, upload và erasure PostgreSQL qua. Hai ca lỗi I/O đỏ trước sửa. |
| 2 | [x] | BE-14 | Cách ly lỗi retention theo meeting | `4f50f82` | 7 ca retention qua; lượt sau dọn được tệp còn lại. |
| 3 | [x] | BE-14, BE-18 | Dọn artifact sinh sau khi audio đã hết hạn | `d4720e2` | 8 ca retention và rerun qua. |
| 4 | [x] | BE-18 | Kiểm xóa lại tài khoản sau lỗi storage | `f9caae7` | 3 ca erasure PostgreSQL qua. |
| 5 | [x] | BE-15, BE-18 | Bỏ checkpoint đến muộn sau khi meeting bị xóa | `4cc135b` | 17 ca erasure và worker qua; ca PostgreSQL đỏ trước sửa với ObjectDeletedError. |
| 6 | [x] | BE-14 | Lọc ứng viên retention trong SQL | `1b57932` | 8 ca retention qua; DB chỉ trả một ứng viên có thể dọn trong bộ dữ liệu đối chứng. |
| 7 | [x] | BE-14 | Quét retention theo lô | `2ed0426` | 9 ca retention qua; năm meeting trên ba lô, vẫn quét đến cuối khi hàng đầu gặp lỗi. |
| 8 | [x] | BE-14 | Đếm và cắt key hết hạn bằng SQL | `aae13b6` | 9 ca retention qua; key đúng mốc vẫn được giữ. |
| 9 | [x] | BE-14, BE-17 | Bảo toàn checkpoint khi job đang hẹn retry | `450030d` | 2 ca khóa summary/action item trên PostgreSQL qua. |
| 10 | [x] | BE-14 | Khóa lô retention và kiểm job mới sau khi lấy khóa | `5994ce6` | 31 ca qua; ca hai kết nối đỏ trước sửa vì API trả 202 rồi cleanup vẫn xóa workdir. |
| 11 | [x] | BE-18 | Kiểm xóa lại sau lỗi transaction PostgreSQL | `aaa2a25` | 5 ca erasure qua và meeting của tài khoản đối chứng còn nguyên. |
| 12 | [x] | BE-14, BE-19 | Báo lỗi retention trên CLI và worker log | `e409ee0` | 10 ca retention qua; dry-run và lượt phục hồi trả 0, lượt còn lỗi trả 1. |
| 13 | [x] | BE-18, BE-19 | Bổ sung runbook phục hồi xóa dữ liệu | `b1182ea` | 2 ca thực hành PostgreSQL qua. Thời gian lần chạy đã ghi trong runbook. |
| 14 | [x] | BE-18, G0 | Áp hạn SQL cho cả file kiểm thử erasure và ghi kết quả ngày | commit này | Ca kiểm cấu trúc yêu cầu `pytestmark` ở cấp file. Đối chiếu 13 hash và kết quả bên dưới. |

## Kiểm tra cuối ngày

Ruff lint và format check qua trên 198 tệp khi loại thư mục pytest cũ mà Windows chặn đọc. Chạy suite trên PostgreSQL 16 trong container riêng, ffprobe thật và storage tạm.

Lượt chạy chung đầu tiên có 688 test qua, 1 fail và 4 skip trong 274,95 giây. Test cấu trúc yêu cầu `pg_concurrent` ở cấp file thay cho decorator ở một test. Đã chuyển khai báo sang `pytestmark` trong file kiểm thử xóa. Lượt đầu cũng có cảnh báo giải mã UTF-8 khi đọc log của subprocess trên Windows. Lượt xác nhận đặt `PYTHONIOENCODING=utf-8` cho subprocess.

Lượt xác nhận chạy `python -m pytest -q -ra --tb=line` trong venv backend, với database riêng cho từng nhóm, Python 3.12.13, PostgreSQL 16.15, `CI=true` và `REQUIRE_FFPROBE=1`.

| Nhóm chọn từ `backend/` | Qua | Skip |
|---|---:|---:|
| `tests/api tests/contract tests/privacy` | 254 | 0 |
| `tests/unit` | 297 | 4 |
| `tests/reliability` | 3 | 0 |
| 10 file đầu trong `tests/integration/test_*.py` theo tên | 84 | 0 |
| Các file integration còn lại | 51 | 0 |
| **Tổng** | **689** | **4** |

Cả năm nhóm trả mã 0. Bốn ca skip do PostgreSQL thử chỉ bind IPv4, Windows thiếu API ghim CPU và `/proc` của Linux, và môi trường không cấp quyền tạo symlink. `python scripts/generate_openapi.py --check` xác nhận OpenAPI khớp.

- [Runbook phục hồi và số đo thực hành](../../docs/backend/BE-19.md#12-khôi-phục-thao-tác-xóa-dữ-liệu-chưa-hoàn-tất)
- Công việc tiếp nối ngày 09/12 gồm lưu dấu xử lý khi upload thất bại và bước xóa tệp tạm cũng gặp lỗi.
