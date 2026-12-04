# VT-018 · Gỡ ngược từng bản sửa của #95 (2026-12-03)

Người chạy: C. Code: `main` `f126de2` (sau #95, #94) cộng test `xfail` của C (`d386231`, chỉ thêm test). Mục đích: mỗi bản sửa của B trong #95 phải có test đỏ khi bản sửa bị gỡ.

- **Danh sách mutant:** [`mutants-95.json`](mutants-95.json), đặt **trước** khi chạy. Mỗi mutant đưa một chỗ về hành vi trước #95.
- **Lệnh:** `scripts/mutation_matrix.py` (như ngày 12-02), trên PostgreSQL 16. Kết quả: [`01-reverse-95.log`](01-reverse-95.log), [`01-reverse-95.json`](01-reverse-95.json).
- **Baseline:** 28 test, 0 fail sẵn. Working tree sạch sau khi chạy (`git status` không có file app bị sửa).

| Mutant | Gỡ bản sửa | Kết quả |
|---|---|---|
| R01 | Dấu upload dùng tiêu đề gốc, không gồm tên file (việc 1) | KILLED, 1 test |
| R02 | Tóm tắt chỉ `pending` khi job chạy lại từ `summarize` (việc 2) | KILLED, 3 test |
| R03 | `PATCH` đoạn thoại không khóa hàng cuộc họp (việc 3) | KILLED, 1 test |
| R04 | `PATCH` người nói không khóa hàng cuộc họp (việc 3) | **SURVIVED** |
| R05 | `POST /jobs` không khóa hàng cuộc họp (việc 3) | KILLED, 1 test |
| R06 | Nhánh race chỉ trả 422 khi bản ghi đã `completed` (việc 4) | KILLED, 1 test |
| R07 | Danh sách không trả `latest_job_status` (việc 6) | KILLED, 1 test |

**6/7 KILLED.** R04 sống vì test khóa của #95 chỉ chạy đường sửa đoạn thoại, không có test song song cho đổi tên người nói. Giao B ngày 12-03.

Lệnh, chạy từ gốc repo:

```bash
DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55432/c_test \
python3 scripts/mutation_matrix.py docs/evidence/vt-018/mutation-2026-12-03/mutants-95.json --cwd backend \
  --tests tests/integration/test_rerun_in_progress_postgres.py tests/integration/test_idempotency_payload_postgres.py \
          tests/api/test_poll_query_budget.py tests/api/test_upload_idempotency_rt07.py tests/unit/test_idempotency_service.py \
  --out docs/evidence/vt-018/mutation-2026-12-03/01-reverse-95.json
```

## Sau việc 2 của B ngày 2026-12-03

Chạy lại cùng script, cùng 7 mutant và cùng 5 file test trên đúng phiên bản sau việc 1–2 (chưa thêm timeout/upload): **7/7 KILLED**, baseline **29 test, 0 fail sẵn**. [JSON](02-reverse-95-after-b.json), [log](02-reverse-95-after-b.log). R04 bị bắt bởi `test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock[speaker]` dùng hai kết nối riêng. Số test bắt R01–R07 lần lượt là **1, 3, 2, 1, 2, 1, 1**.

Không sửa script của C hoặc đặc tả mutant. Chạy trên bản sao nguồn riêng `reports/dec03/commit2-mutation/backend`, với `PYTHONPATH` trỏ bản sao backend/pipeline, PostgreSQL 16 kiểm thử riêng và virtualenv có sẵn (`UV_NO_SYNC=1`). Bản sao gồm nguồn nền cộng đúng thay đổi việc 1–2; nguồn working tree không bị mutate. Đây là phép đo cho commit 2, phân biệt với phép đo 37 test trên nguồn cuối phía dưới.

Lệnh từ gốc repo, sau khi chuẩn bị bản sao và cấu hình DB kiểm thử, `DEBUG=false`, JWT kiểm thử đủ dài, `PYTHONUTF8=1`, `CI=1`:

```powershell
backend/.venv/Scripts/python.exe scripts/mutation_matrix.py docs/evidence/vt-018/mutation-2026-12-03/mutants-95.json --cwd reports/dec03/commit2-mutation/backend --tests tests/integration/test_rerun_in_progress_postgres.py tests/integration/test_idempotency_payload_postgres.py tests/api/test_poll_query_budget.py tests/api/test_upload_idempotency_rt07.py tests/unit/test_idempotency_service.py --out docs/evidence/vt-018/mutation-2026-12-03/02-reverse-95-after-b.json
```

## Sau bản sửa của B ngày 2026-12-03

Ma trận gốc 7 mutant, cùng 5 file test, **7/7 KILLED**, baseline **37 test, 0 fail sẵn**. [JSON](03-reverse-95-final-tree.json), [log](03-reverse-95-final-tree.log). R04 nay bị bắt bởi ca đổi tên speaker dùng hai kết nối, và ca hết hạn khóa speaker; không còn dựa vào test segment để suy ra đường speaker an toàn.

| Mutant | Số test bắt được sau B |
|---|---:|
| R01 | 1 |
| R02 | 3 |
| R03 | 3 |
| R04 | 2 |
| R05 | 3 |
| R06 | 1 |
| R07 | 1 |

Chạy script gốc của C, không sửa script hoặc đặc tả mutant. Vì working tree đang chờ duyệt commit, nguồn được sao chép sang `reports/dec03/mutation-snapshot/` (không commit), rồi đặt `--cwd` vào `backend/` của bản sao. `PYTHONPATH` trỏ bản sao backend/pipeline; đã kiểm đường dẫn import thực. Script chỉ sửa từng file trong bản sao và khôi phục ở `finally`; nguồn làm việc không bị mutate. Hash trước chạy và hash UTF-8 chuẩn hóa xuống dòng nằm trong [mutation-source.json](../../../backend/measurements-2026-12-03/mutation-source.json). Các dependency có sẵn được dùng qua `UV_NO_SYNC=1`, `UV_PROJECT_ENVIRONMENT` trỏ virtualenv kiểm thử.

Lệnh từ gốc repo (biến môi trường `DATABASE_URL` trỏ DB PostgreSQL 16 kiểm thử riêng, `DEBUG=false`, JWT kiểm thử đủ dài, `PYTHONUTF8=1`, `CI=1`):

```powershell
backend/.venv/Scripts/python.exe scripts/mutation_matrix.py docs/evidence/vt-018/mutation-2026-12-03/mutants-95.json --cwd reports/dec03/mutation-snapshot/backend --tests tests/integration/test_rerun_in_progress_postgres.py tests/integration/test_idempotency_payload_postgres.py tests/api/test_poll_query_budget.py tests/api/test_upload_idempotency_rt07.py tests/unit/test_idempotency_service.py --out docs/evidence/vt-018/mutation-2026-12-03/03-reverse-95-final-tree.json
```

### Giới hạn của lần chạy sau B

Chỉ 7 mutant, một mutant cho mỗi chỗ sửa, chạy trên 5 file test chọn sẵn. Không phải mutation score của cả repo. Lỗ khóa khi có `Idempotency-Key` (test `xfail` của C) là lỗi riêng, không phải mutant.
