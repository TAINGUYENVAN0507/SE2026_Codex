# Bằng chứng kiểm thử backend ngày 2026-12-07

## Hồi quy với PostgreSQL

- [Q02](mutation-97/report.json) làm 5 test thất bại sau 23,102 giây khi bỏ thời hạn khóa. Baseline qua 5 test, nhóm marker qua 35 test trên PostgreSQL 16.
- [Ma trận #100](mutation-100/report.json) có baseline 62 test qua và 9/9 mutant bị bắt. R02 bị bắt bởi test nạp trước tóm tắt trong session của worker, sửa bằng kết nối khác, rồi lưu lại.
- Worker có hai ca giữ khóa trên tóm tắt và công việc. [Trước sửa](03-worker-red.log), cả hai ca chạm `statement_timeout` của test. [Sau sửa](03-worker-green.log), cả hai ca dùng `lock_timeout`, rollback, tự thử lại và lưu artifact đã có.
- [Hai mươi lượt sửa song song](04-parallel-edits.log) có 201 phản hồi 200, 199 phản hồi 409 và 0 phản hồi 503 hoặc 500. Các chỉnh sửa thành công có đúng một audit event; PostgreSQL giữ dữ liệu tóm tắt và công việc tương ứng.
- [Thực hành runbook](09-worker-runbook.log) quan sát được PID đang giữ khóa, trạng thái `retry_scheduled` và sự kiện của worker. Sau khi phiên giữ khóa rollback, job chuyển `succeeded` ở lượt thử tiếp theo.

Các lệnh dưới đây chạy từ `backend/` với `DATABASE_URL` trỏ đến PostgreSQL kiểm thử trống.

```bash
uv run python scripts/reverse_mutants.py \
  --spec ../docs/evidence/vt-018/mutation-2026-12-04/mutants-97.json --only Q02 \
  --tests tests/integration/test_meeting_lock_runbook.py \
    tests/integration/test_rerun_in_progress_postgres.py::test_busy_meeting_lock_returns_503_with_a_bounded_wait \
  --out ../docs/backend/measurements-2026-12-07/mutation-97/report.json
uv run python scripts/reverse_mutants.py \
  --spec ../docs/evidence/vt-018/mutation-2026-12-07/mutants-100.json \
  --tests tests/unit/test_persist_summary.py tests/integration/test_summary_edit_during_persist_postgres.py \
    tests/integration/test_summary_lock_refresh_postgres.py tests/integration/test_summary_persist_runbook.py \
    tests/integration/test_field_limits_postgres.py tests/contract/test_error_codes.py \
  --out ../docs/backend/measurements-2026-12-07/mutation-100/report.json
uv run pytest -q -s tests/integration/test_worker_summary_lock_timeout_postgres.py \
  tests/integration/test_summary_and_task_edit_burst_postgres.py \
  tests/integration/test_worker_summary_lock_runbook.py
```

Ma trận mutation kiểm code trước thay đổi timeout của worker. Khi chạy lại ma trận
sau khi thêm mã lỗi mới, dùng cây code ở commit kiểm thử hồi quy #100 để giữ đúng baseline.

## Tranh chấp khóa trên Linux

Mỗi loại có 20 request HTTP vào bốn tiến trình Uvicorn trên Linux WSL2
và PostgreSQL 16.15, với một cơ sở dữ liệu riêng cho mỗi loại.

| Kịch bản | 200 | 409 | 503 | 500 | p50 (ms) | p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| [Cùng một tóm tắt và cùng version](contention-linux/summary/summary.json) | 1 | 19 | 0 | 0 | 845,616 | 903,692 |
| [Hai mươi công việc khác nhau](contention-linux/action-items/summary.json) | 20 | 0 | 0 | 0 | 851,857 | 1059,569 |
| [Hai mươi đoạn thoại](contention-linux/segments/summary.json) | 20 | 0 | 0 | 0 | 846,525 | 1065,713 |

Chạy `uv run python scripts/measure_segment_contention.py --kind summary --out <thư_mục>`;
các giá trị còn lại của `--kind` là `action-items` và `segments`. Mỗi lượt cần DB
trống. Ma trận hồi quy chạy trong lúc lấy mẫu tranh chấp trên cùng máy, nên số
độ trễ phản ánh tải nền của phiên này. Các file `lock-wait-samples.json` lưu
cận dưới thời gian chờ từ mẫu PostgreSQL.

## API trong Docker Compose

Chạy [script PowerShell](compose/run.ps1) từ máy Windows có Docker Desktop
và môi trường `backend/.venv`. Script dùng project `codex1207load` riêng,
chạy hai mức tải xen kẽ và tạo mới database, volume storage và metrics trước
mỗi lượt. [Cấu hình máy và container](compose/env.json) ghi giới hạn tài nguyên
trên thực tế.

Sáu lượt dùng image đã dựng từ mã ứng dụng `f87ad49`, API bốn tiến trình và
worker fake. Máy Windows có CPU Ryzen 7 H 255, 8 nhân, 16 luồng và 16,44 GB
RAM. Docker Desktop 29.6.1 với Compose 5.2.0 nhận 16 CPU và 7,96 GB RAM.
Các container dùng chung giới hạn của máy ảo, không đặt riêng hạn CPU hoặc
RAM. PostgreSQL đặt `max_connections=100`.

| Client đồng thời | Lượt | p95 upload (s) | p95 upload và poll (s) | Lỗi request | Mốc upload ≤ 1,5 s |
|---|---:|---:|---:|---:|---|
| 247 | [1](compose/247-1/summary.json) | 8,7301 | 6,8154 | 0 | Vượt |
| 247 | [2](compose/247-2/summary.json) | 4,5643 | 3,5683 | 0 | Vượt |
| 247 | [3](compose/247-3/summary.json) | 4,2575 | 3,3351 | 0 | Vượt |
| 40 | [1](compose/40-1/summary.json) | 1,0123 | 0,8732 | 0 | Đạt |
| 40 | [2](compose/40-2/summary.json) | 1,1651 | 1,0653 | 0 | Đạt |
| 40 | [3](compose/40-3/summary.json) | 0,9144 | 0,8456 | 0 | Đạt |

Mỗi lượt tìm kiếm bốn lần trên mỗi client. Client Windows đi qua cổng Docker
Desktop trên cùng máy với server Linux; phép đo không tách thời gian máy khách
khỏi thời gian chuyển tiếp qua WSL2.

## Gate trước khi chốt công việc

Trên Linux WSL2, Ruff lint và format qua trên checkout Git, với 197 file đã
đúng format. Bản mã nguồn xuất từ `06ab305` dùng Python 3.12.16 và PostgreSQL
16.15 riêng. Chạy toàn bộ pytest với `CI=true` và `REQUIRE_FFPROBE=1` được
682 passed, 0 skipped và 0 xfailed, trong 318,97 giây. OpenAPI không drift.
Frontend qua `npm run typecheck`; chạy lại `npm run gen:api` không đổi kiểu.
[Log gate Linux](10-linux-gate-final.log).
