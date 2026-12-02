# VT-018 · Chạy lại mutation trên `main` `abe90c8` (2026-12-02)

Người chạy: C. Mục đích: kiểm rằng các test bắt mutant ngày 11-07 và 11-12 vẫn bắt được sau 20 đợt sửa lỗi (đến #90, #92). Working tree sạch trước và sau khi chạy (`git status` không có file app bị sửa).

| Lệnh | Mutant | Kết quả 11-07 / 11-12 | Kết quả 12-02 |
|---|---|---|---|
| `scripts/mutation_check.py`, [`01-can-retry.log`](01-can-retry.log) | `Job.can_retry`: `max_attempts > self.attempt` → `>=` | KILLED | **KILLED**, 5 test fail |
| `scripts/mutation_check.py`, [`02-preprocess-duration.log`](02-preprocess-duration.log) | `preprocess.py`: `duration > max_sec` → `>=` | KILLED (sau khi thêm test biên) | **KILLED**, 1 test fail trên 318 |
| `scripts/mutation_matrix.py`, [`03-matrix-reviewed.log`](03-matrix-reviewed.log), [`03-matrix-reviewed.json`](03-matrix-reviewed.json) | 24 mutant của `docs/evidence/vt-018/ai-tests/mutants.json` trên `tests/unit/test_vt018_ai_reviewed.py` | 24/24 sau review | **24/24 KILLED**, baseline 42 test, 0 fail sẵn |

Mutant 1 nay bị 5 test bắt (11-07: 1 test), vì sau 11-07 có thêm test ở worker và API dùng `can_retry`.

Lệnh, chạy từ gốc repo:

```bash
python3 scripts/mutation_check.py backend/app/db/models/job.py 'max_attempts > self.attempt' \
  --cwd backend -- uv run pytest -q -p no:cacheprovider tests/unit/test_vt018_can_retry.py
python3 scripts/mutation_check.py pipeline/meeting_pipeline/stages/preprocess.py 'if duration > max_sec:' \
  --cwd pipeline -- uv run pytest -q -p no:cacheprovider tests/unit
python3 scripts/mutation_matrix.py docs/evidence/vt-018/ai-tests/mutants.json --cwd backend \
  --tests tests/unit/test_vt018_ai_reviewed.py --out docs/evidence/vt-018/mutation-2026-12-02/03-matrix-reviewed.json
```

## Giới hạn

Mutant thủ công và danh sách mutant cố định, không phải mutation score của cả repo. Ma trận 24 mutant không độc lập với bộ test vì bản review đã sửa theo các mutant sống sót (xem `../ai-tests/04-review.md`).
