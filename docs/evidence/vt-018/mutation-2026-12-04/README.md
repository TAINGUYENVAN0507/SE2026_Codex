# VT-018 · Gỡ ngược từng bản sửa của #97 (2026-12-04)

Người chạy: C. Code: `main` `a704f48` (sau #97, #98) cộng test `xfail` của C (`a7b0f67`, chỉ thêm test). Mục đích: mỗi bản sửa của B trong #97 phải có test đỏ khi bản sửa bị gỡ.

- **Danh sách mutant:** [`mutants-97.json`](mutants-97.json), đặt **trước** khi chạy.
- **Lệnh:** `scripts/mutation_matrix.py`, trên PostgreSQL 16, 7 file test liên quan (lệnh ở dưới). Kết quả: [`01-reverse-97.log`](01-reverse-97.log), [`01-reverse-97.json`](01-reverse-97.json).
- **Baseline:** 68 test, 0 fail sẵn. Working tree sạch sau khi chạy.

| Mutant | Gỡ bản sửa | Kết quả |
|---|---|---|
| Q01 | Không khóa lại hàng cuộc họp sau commit `Idempotency-Key` (việc 1) | KILLED, 2 test |
| Q02 | Không đặt `lock_timeout`, chờ khóa vô hạn (việc 3) | KILLED, 6 test, **nhưng chỉ sau khi C ngắt kết nối treo** (xem dưới) |
| Q03 | Hết hạn chờ khóa thành lỗi 500 thay vì 503 (việc 3) | KILLED, 6 test |
| Q04 | Không rollback sau khi hết hạn chờ khóa (việc 3) | KILLED, 1 test |
| Q05 | Bỏ `populate_existing` khi khóa lại | **SURVIVED** |
| Q06 | File quá lớn không dọn thư mục (việc 4) | **SURVIVED** |
| Q07 | Lưu file lỗi không dọn thư mục (việc 4) | KILLED, 1 test |

**5/7 KILLED.**

## Q02: test treo thay vì fail

Với Q02, request chờ khóa không có giới hạn, còn test giữ khóa ở kết nối khác và chờ request đó trả lời. Hai bên chờ nhau. Test không có hạn giờ riêng, nên lượt chạy treo:

- 10:04:18: request đã chờ khóa 18 phút; C ngắt kết nối đó bằng `pg_terminate_backend`.
- 10:06:44: một test khác treo 129 giây; C ngắt tương tự.

Sau khi bị ngắt, request lỗi và 6 test fail, nên script ghi KILLED. Mutant bị phát hiện, nhưng chỉ vì có người ngắt; trên CI, lượt chạy sẽ treo tới khi hết giờ của job. Giao B ngày 12-04: test khóa phải có hạn giờ riêng và fail nhanh.

## Hai mutant sống

- **Q05:** bỏ `populate_existing=True` ở câu khóa lại sau commit idempotency. Chưa rõ có tương đương không: sau commit, SQLAlchemy mặc định đã expire các object (`expire_on_commit`), nên lần đọc sau có thể vẫn lấy dữ liệu mới. B được giao chứng minh tương đương hoặc thêm test.
- **Q06:** file vượt giới hạn dung lượng mà không dọn thư mục, không test nào đỏ. Test đường lỗi upload của #97 chỉ ép lỗi lưu file chung (Q07), không ép `FileTooLargeError`. Giao B.

Lệnh, chạy từ gốc repo (`backend/appdata` tạm cất đi):

```bash
DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55432/c_test \
python3 scripts/mutation_matrix.py docs/evidence/vt-018/mutation-2026-12-04/mutants-97.json --cwd backend \
  --tests tests/integration/test_rerun_in_progress_postgres.py tests/integration/test_idempotency_payload_postgres.py \
          tests/integration/test_meeting_lock_runbook.py tests/api/test_patch_segment.py \
          tests/api/test_patch_speaker_and_summary.py tests/api/test_upload_idempotency_rt07.py \
          tests/unit/test_admission_control.py \
  --out docs/evidence/vt-018/mutation-2026-12-04/01-reverse-97.json
```

## Giới hạn

7 mutant, một mutant cho mỗi chỗ sửa, 7 file test chọn sẵn. Không phải mutation score của cả repo.
