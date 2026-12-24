# Bằng chứng kiểm toán chỉnh sửa (Edit Audit — BE-12, AUD-11)

- **Ngày kiểm chứng:** 2026-12-24 (`main` tại `d6ac797`).
- **Phạm vi:** Cơ chế ghi lịch sử chỉnh sửa bất biến (`edit_events`), trigger bảo vệ tầng cơ sở dữ liệu trên PostgreSQL 16, API truy vấn `GET /api/v1/meetings/{id}/edits` và kiểm soát quyền xem.

---

## 1. Thiết kế bảo vệ tính toàn vẹn của nhật ký chỉnh sửa

| Thành phần | Vị trí trong repo | Hành vi được kiểm chứng |
|---|---|---|
| Bảng `edit_events` | `backend/app/db/models/edit_event.py`, migration `0003_transcript_summary_audit` | Ghi nhận đầy đủ `meeting_id`, `actor_user_id`, `entity_type`, `entity_id`, `field`, `before_value`, `after_value`, `created_at` mỗi khi chỉnh sửa transcript, tên người nói, tóm tắt hoặc công việc. |
| Trigger chống xóa trực tiếp (append-only) | `backend/alembic/versions/0004_prevent_edit_events_delete.py` | Trigger `trg_prevent_edit_events_delete` chặn mọi lệnh `DELETE` trực tiếp lên `edit_events` bằng ngoại lệ (`edit_events table is append-only and does not allow DELETE operations.`). |
| Cho phép xóa theo cascade khi xóa cuộc họp | `backend/alembic/versions/0005_edit_events_cascade_delete.py` | Cập nhật trigger cho phép xóa theo `ON DELETE CASCADE` (`pg_trigger_depth() > 1` trên PostgreSQL) khi chủ sở hữu chủ động xóa cuộc họp hoặc xóa tài khoản (BE-18, PRIV-13), vẫn chặn mọi `DELETE` lẻ trực tiếp. |
| API lịch sử chỉnh sửa | `backend/app/api/v1/edits.py` (`GET /api/v1/meetings/{id}/edits`) | Hỗ trợ lọc theo `entity_type`, `entity_id`, `field`, phân trang theo `(page, page_size)` và `(limit, offset)`, sắp xếp mới nhất đứng trước. |
| Giới hạn quyền xem (PRIV-12, PRIV-18) | `backend/app/services/meetings/access.py`, `backend/tests/privacy/test_priv18_roles.py` | Chỉ chủ cuộc họp đọc được `/edits`. Người lạ nhận `404 MEETING_NOT_FOUND`; người được chia sẻ (viewer) bị chặn bằng `403 FORBIDDEN` để không thấy lịch sử sửa và nội dung AI đã xóa bỏ. |

---

## 2. Lệnh chạy lại và kết quả thật (2026-12-24)

Chạy trên Windows 11 với PostgreSQL 16 (`DATABASE_URL=postgresql+psycopg://postgres:***@127.0.0.1:5432/codex_b_20261223`, `CI=1`, `PIPELINE_RESIDENT=0`):

```bash
cd backend
uv run pytest -q tests/api/test_meeting_edits.py tests/integration/test_erasure_postgres.py
```

```text
..................                                                       [100%]
18 passed in 20.34s
```

Kiểm tra phân quyền người xem không đọc được lịch sử sửa và bản AI gốc nằm trong bộ `tests/privacy/`:

```bash
cd backend
uv run pytest -q tests/privacy/
```

```text
207 passed in 72.42s (0:01:12)
```

---

## 3. Giới hạn đã biết

- Các bài test `tests/api/test_meeting_edits.py` dùng SQLite in-memory; trigger PostgreSQL thật (`pg_trigger_depth()`) và xóa cascade từ Alembic migration được xác minh trong `tests/integration/test_erasure_postgres.py` trên PostgreSQL 16.
- Hiện chưa có giao diện xem bảng lịch sử chỉnh sửa cho người dùng cuối; dữ liệu truy vấn qua REST API `GET /api/v1/meetings/{id}/edits`.
