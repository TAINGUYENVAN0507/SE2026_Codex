# VT-018 · Bằng chứng và cách chạy lại

Chạy từ gốc repo. Ngày kiểm: 2026-11-07, nhánh `tainguyen-vt018-tests` (xếp trên `tainguyen-vt018`, PR #35).

## Chạy test của bài

```bash
cd backend
uv run pytest tests/unit/test_vt018_rerun_progress.py tests/unit/test_vt018_pairwise.py \
  tests/unit/test_vt018_can_retry.py tests/unit/test_engine_reuse.py \
  tests/unit/test_migration_0006_segments_unique.py tests/unit/test_migration_0007_job_times.py
```

Hai file migration cần Postgres (skip khi không có). Dựng Postgres không cần Docker: `initdb` + `pg_ctl` trong `/usr/lib/postgresql/16/bin`, rồi đặt `DATABASE_URL`.

| Tệp | Nội dung |
|---|---|
| `01-red.log` | 5 test đỏ trước khi vá, mỗi test fail đúng assert (không phải lỗi fixture) |
| `02-green-rerun.log`, `03-green-progress.log` | Sau vá |
| `pairwise.md` | 20 ca thay cho 120 tổ hợp; sinh bằng `python -m tests.unit.test_vt018_pairwise` |
| `mutation.md` | Mutation `>` → `>=`: 1 mutant bị bắt ngay, 1 mutant sống sót rồi bị bắt sau khi thêm test |
| `load-40-before/`, `load-40/` | Đo 40 client đồng thời trước và sau khi sửa engine DB |
| `load-40-after/` | 40 client sau khi giới hạn request đang xử lý (2026-11-09) |
| `load-40-2026-11-10/` | 40 client trên `main` sau #44, #45, 3 lượt (2026-11-10) |
| `load-40-2026-11-11/` | 40 client trên `main` sau #47, #48: 3 lượt, cộng A/B xen kẽ với bản trước #48 (2026-11-11) |
| `load-40-2026-11-12/` | 40 client trên `main` đã đóng băng (`d9c2d50`): 6 lượt, 5 đạt, 1 không đạt (p95 1,56 s) (2026-11-12) |
| `ai-tests/` | Test do AI sinh cho retry và hàng đợi job: prompt, plan thô, test thô, ma trận mutation trước và sau khi xóa hoặc sửa test yếu (2026-11-12) |
| `03-red-retention-docs.log` | Test đỏ khi tài liệu ghi hạn lưu trữ khác cấu hình (2026-11-09) |
| `04-red-ffprobe.log` | 5 test upload đỏ trên máy có ffprobe, xanh trên CI vì CI không có ffprobe; nguyên nhân và kết quả sau sửa (2026-11-10) |

## Coverage (line + branch)

```bash
cd backend && uv run pytest tests/unit/test_vt018_*.py tests/unit/test_engine_reuse.py \
  tests/unit/test_persist_transcript.py tests/unit/test_worker_*.py \
  --cov=app --cov-branch --cov-report=term-missing
```

Dùng `--cov=app`. Dạng `--cov=app.worker --cov=app.api.v1.jobs` làm coverage import module sớm và khiến fixture đăng nhập fail (22 failed, 34 errors) dù chạy không coverage thì 67 pass.

Kết quả của bộ test trên, cho các module liên quan tới bài:

| Module | Line | Branch | Chưa phủ |
|---|---|---|---|
| `db/models/job.py` | 100 % | – | – |
| `worker/reaper.py` | 100 % | 100 % | – |
| `worker/queue.py` | 96 % | 100 % | `validate_transition` nhánh lỗi (87-95) |
| `worker/persister.py` | 85 % | 11 nhánh một phần | đường lỗi schema, summary `disabled` |
| `worker/runner.py` | 80 % | 21 nhánh một phần | hủy job, SIGTERM, hết lease (451-465) |
| `api/v1/jobs.py` | 85 % | 2 nhánh một phần | dòng 42, 49 |

Tổng `app/` của bộ này là 57 % (2603 dòng): bộ test chỉ nhắm vào luồng retry, nên con số tổng không nói gì về phần còn lại. Coverage không chứng minh test đủ mạnh; mutation ở `mutation.md` mới là phép thử đó, và nó tìm ra 1 lỗ hổng mà coverage không thấy.

### Đo lại trên `main` đã đóng băng (2026-11-12)

Cùng lệnh ở trên, trên `d9c2d50` cộng các test AI đã review: 113 passed. Cột Cover là số pytest-cov in ra khi bật `--cov-branch`, tính chung dòng và nhánh.

| Module | Cover | Dòng chưa phủ |
|---|---|---|
| `db/models/job.py` | 100 % | – |
| `worker/queue.py` | 100 % | – |
| `worker/reaper.py` | 100 % | – |
| `worker/retry.py` | 100 % | – |
| `worker/persister.py` | 85 % | đường lỗi schema, summary `disabled` |
| `worker/runner.py` | 78 % | hủy job, SIGTERM, hết lease |
| `api/v1/jobs.py` | 88 % | 95, 134, 273-284 |

### Đo lại trên `main` `abe90c8` (2026-12-02, sau #90 và #92)

Cùng lệnh ở trên, cộng các test AI đã review: **118 passed**.

| Module | Cover 11-12 | Cover 12-02 | Ghi chú |
|---|---|---|---|
| `db/models/job.py` | 100 % | 100 % | |
| `worker/queue.py` | 100 % | 100 % | |
| `worker/reaper.py` | 100 % | 100 % | |
| `worker/retry.py` | 100 % | 100 % | |
| `worker/persister.py` | 85 % | 85 % | |
| `worker/runner.py` | 78 % | 79 % | #90 gom các nhánh `failed` về một hàm |
| `api/v1/jobs.py` | 88 % | 88 % | |

Cả bộ, không chỉ phần retry:

| Bộ test | Lệnh | Kết quả | Cover (dòng + nhánh) |
|---|---|---|---|
| Backend trên PostgreSQL 16 | `uv run pytest --cov=app --cov-branch` (`backend/appdata` tạm cất đi) | 612 passed, 3 xfailed (giao B ngày 12-02) | **90 %** `app/` (3412 dòng, 768 nhánh) |
| Pipeline unit | `uv run --with pytest-cov pytest tests/unit --cov=meeting_pipeline --cov-branch` (pipeline chưa khai báo `pytest-cov`) | 318 passed | **94 %** (2093 dòng); `stages/preprocess.py` 57 % vì phần gọi ffmpeg thật chỉ chạy ở test model |

### Đo lại trên `main` `13a8c8e` (2026-12-07, sau #100 và #101)

Cả bộ, cùng lệnh như ngày 12-04. Chạy trên `8ae57b2`, tức `main` `13a8c8e` cộng hai test của C (`bea74e5`, `1a6afd6`). Các commit sau đó của C chỉ thêm tài liệu và bằng chứng.

| Bộ test | Kết quả | Cover |
|---|---|---|
| Backend trên PostgreSQL 16 (`--cov=app --cov-branch`, worktree sạch) | 654 passed, 0 skipped, 0 xfailed | **92 %** `app/` (3449 dòng, 766 nhánh) |
| Frontend (`npm run test:coverage`) | 423 passed + 1 `it.fails` (vòng 409 của công việc, giao A ngày 12-07) / 71 file | dòng **89,59 %**, nhánh **85,21 %**; ngưỡng 88 / 84 |
| Pipeline | không đổi từ 12-02 (#100, #101 không sửa `pipeline/`) | 94 % |

Các file #100 sửa hoặc liên quan:

| File | 12-04 | 12-07 | Ghi chú |
|---|---|---|---|
| `worker/persister.py` | 88 % | 89 % | gỡ ngược 9 chỗ sửa của #100: 8 bị bắt; R02 (`populate_existing`) sống |
| `api/v1/summary.py` | 91 % | 97 % | |
| `api/v1/action_items.py` | | 84 % | |
| `services/action_items.py` | | 94 % | |
| `services/meetings/locking.py` | 92 % | 92 % | |
| `services/meetings/upload.py` | 91 % | 91 % | |

### Đo lại trên `main` `a704f48` (2026-12-04, sau #97 và #98)

Cả bộ, cùng lệnh như ngày 12-03:

| Bộ test | Kết quả | Cover |
|---|---|---|
| Backend trên PostgreSQL 16 (`--cov=app --cov-branch`, `backend/appdata` tạm cất đi) | 640 passed, 1 xfailed (bản sửa tóm tắt bị worker ghi đè, giao B ngày 12-04) | **92 %** `app/` (3445 dòng, 768 nhánh) |
| Frontend (`npx vitest run --coverage`, trên cây gộp trước khi merge) | 413 passed / 67 file | dòng **89,01 %**, nhánh **85,08 %**; ngưỡng mới của A (#98) là 88 / 84 |
| Pipeline | không đổi từ 12-02 (#97, #98 không sửa `pipeline/`) | 94 % |

Các file #97 sửa hoặc liên quan:

| File | 12-03 | 12-04 | Ghi chú |
|---|---|---|---|
| `api/v1/segments.py` | 86 % | 100 % | việc 5 của B: thêm test, bỏ ba chỗ kiểm không chạy tới được |
| `api/v1/speakers.py` | 90 % | 99 % | |
| `api/v1/jobs.py` | 99 % | 97 % | thêm nhánh khóa lại sau commit idempotency |
| `services/meetings/upload.py` | 72 % | 91 % | việc 4 của B; vẫn còn mutant Q06 (file quá lớn) sống |
| `services/meetings/locking.py` | mới | 92 % | mutant Q05 sống |
| `worker/persister.py` | | 88 % | dòng ghi tóm tắt được chạy, nhưng lỗi ghi đè bản sửa chỉ lộ ra khi ép thứ tự hai kết nối |
| `api/v1/summary.py` | 91 % | 91 % | |

### Đo lại trên `main` `f126de2` (2026-12-03, sau #95 và #94)

Cả bộ, cùng lệnh như ngày 12-02:

| Bộ test | Kết quả | Cover |
|---|---|---|
| Backend trên PostgreSQL 16 (`--cov=app --cov-branch`, `backend/appdata` tạm cất đi) | 625 passed, 1 xfailed (lỗ khóa khi có `Idempotency-Key`, giao B ngày 12-03) | **91 %** `app/` (3413 dòng, 768 nhánh) |
| Frontend (`npx vitest run --coverage`) | 401 passed / 65 file | dòng **89,00 %**, nhánh **84,93 %**; ngưỡng mới của A (#94) là 88 / 83 |
| Pipeline | không đổi từ 12-02 (#94, #95 không sửa `pipeline/`) | 94 % |

Các file #95 sửa (dòng + nhánh):

| File | Cover | Ghi chú |
|---|---|---|
| `api/v1/jobs.py` | 99 % | |
| `services/meetings/edit_guard.py` | 100 % | |
| `services/meetings/queries.py` | 97 % | |
| `services/idempotency/service.py` | 92 % | |
| `api/v1/summary.py` | 91 % | |
| `api/v1/speakers.py` | 90 % | dòng khóa hàng được chạy, nhưng gỡ khóa không làm test nào đỏ (mutant R04, [`mutation-2026-12-03`](mutation-2026-12-03/README.md)) |
| `api/v1/segments.py` | 86 % | |
| `services/meetings/upload.py` | 72 % | |

`speakers.py` 90 % mà mutant R04 vẫn sống: dòng được chạy không có nghĩa là hành vi được kiểm.

Coverage so với mutation ở bộ test AI sinh (`ai-tests/`), khi chạy riêng từng file:

| File test | `retry.py` | `queue.py` | `reaper.py` | Mutant bị giết |
|---|---|---|---|---|
| Bản thô | 100 % | 92 % | 73 % | 18/24 |
| Bản đã review | 100 % | 95 % | 73 % | 24/24 |

Ở bản thô, `retry.py` đã đạt 100 % nhưng mutant bỏ jitter (M03) vẫn sống. Từ bản thô sang bản review, coverage của `queue.py` chỉ tăng 3 điểm, còn số mutant bị giết tăng từ 18 lên 24.

## Kiểm tra flaky

Hai nguy cơ, chạy ngày 2026-11-07:

| Nguy cơ | Vì sao | Cách kiểm | Kết quả |
|---|---|---|---|
| Thời gian | `test_vt018_job_out_has_real_timestamps` so `started_at` với giờ hệ thống; SQLite trả datetime không có múi giờ | Chạy 39 test VT-018 với `TZ=UTC`, `Asia/Ho_Chi_Minh`, `America/Los_Angeles`, `Pacific/Kiritimati`; lặp riêng 2 test về thời gian và retry 8 lần | 39/39 pass ở cả 4 múi giờ; 8/8 lần lặp pass |
| Thứ tự | Các test dùng chung fixture `env` qua import (`test_vt018_can_retry.py`) | Chạy 39 test theo thứ tự ngược | 39/39 pass |

Test về retry không dùng `sleep` chờ giờ thật: lượt chạy lại truyền `now=` cách 1 giờ. Chưa kiểm: chạy song song (`pytest-xdist`), và thời gian khi máy quá tải.

## Tải 40 client

`backend/scripts/load_vt018.py`, kết quả ở `load-40/summary.md`: p95 0,67 s, 0 lỗi, mục tiêu 1,5 s. Trước khi sửa `get_db` dùng chung engine: 10 lỗi 500 `too many clients already`. Phép đo là một lần chạy, một worker, pipeline fake, mọi thành phần chung một máy; xem phần giới hạn trong từng `summary.md`. Sau thay đổi giới hạn request đang xử lý (2026-11-09) chạy lại: p95 0,65 s, 0 lỗi (`load-40-after/`).

## Tải 239 và 247 client (RE-018, AD-018)

Chẩn đoán và sửa: [`../load-247/diagnosis.md`](../load-247/diagnosis.md). Số đo sau sửa: [`../load-247/after/README.md`](../load-247/after/README.md). Tóm tắt trung thực: hết lỗi và hết độ trễ 61 s, nhưng cấu hình mặc định (1 process) vẫn có p95 3,1 đến 3,4 s ở 247 client, trên mốc 2,0 s; 4 process cho p95 1,8 đến 1,9 s khi tính cả poll nhưng p95 chỉ-upload vẫn 2,2 đến 2,4 s.
