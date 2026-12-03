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

## Giới hạn

Chỉ 7 mutant, một mutant cho mỗi chỗ sửa, chạy trên 5 file test chọn sẵn. Không phải mutation score của cả repo. Lỗ khóa khi có `Idempotency-Key` (test `xfail` của C) là lỗi riêng, không phải mutant.
