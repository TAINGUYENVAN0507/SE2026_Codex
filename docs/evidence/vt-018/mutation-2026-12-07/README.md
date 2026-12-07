# VT-018 · Gỡ ngược từng bản sửa của #100 (2026-12-07)

Người chạy: C.

- **Code:** `main` `13a8c8e` (sau #100, #101) cộng hai test của C (`bea74e5`, `1a6afd6`), chỉ thêm test.
- **Mục đích:** mỗi bản sửa của B trong #100 phải có test đỏ khi bản sửa đó bị gỡ.
- **Danh sách mutant:** [`mutants-100.json`](mutants-100.json), 9 mutant, đặt **trước** khi chạy.
- **Lệnh:** `scripts/mutation_matrix.py`, chạy trên PostgreSQL 16 với 5 file test có gọi `persist_summary` hoặc kiểm contract 409 (lệnh ở cuối).
- **Kết quả:** [`01-reverse-100.log`](01-reverse-100.log), [`01-reverse-100.json`](01-reverse-100.json).
- **Baseline:** 61 test, 0 fail sẵn.
- **Thời gian:** 05:40:44 đến 05:59:04 UTC, 1099 s cho baseline cộng 9 mutant, không treo. Working tree sạch sau khi chạy.

| Mutant | Gỡ bản sửa | Kết quả | Test bắt được |
|---|---|---|---|
| R01 | Worker không khóa hàng tóm tắt (việc 1) | KILLED | 1: `test_a_summary_edit_saved_while_the_worker_writes_a_new_summary_is_kept` |
| R02 | Bỏ `populate_existing` khi khóa hàng tóm tắt (việc 1) | **SURVIVED** | 0 |
| R03 | Worker đổi `content` mà không tăng `version` (việc 1) | KILLED | 3 |
| R04 | Tăng `version` cả khi nội dung AI không đổi | KILLED | 1: `test_summary_version_changes_only_when_the_worker_replaces_content[same]` |
| R05 | Xóa cả công việc AI người dùng đã sửa (bỏ `version == 1`) | KILLED | 3 |
| R06 | Xóa cả công việc người dùng tạo (bỏ `source == "ai"`) | KILLED | 1: `test_rerun_only_removes_unedited_ai_action_items` |
| R07 | Xóa công việc theo cách cũ: chọn id rồi xóa theo id (việc 2) | KILLED | 2: test của B (`[action-item]`) và test chờ khóa của C (`bea74e5`) |
| R08 | Log runbook luôn báo không giữ bản sửa (việc 9) | KILLED | 1: `test_runbook_verifies_summary_content_version_event_and_audit` |
| R09 | Log runbook luôn báo nội dung đổi (việc 9) | KILLED | 1: cùng test runbook |

**8/9 KILLED.** Không mutant nào làm treo test. So với ngày 12-04, Q02 phải ngắt kết nối tay; lần này `statement_timeout` trong `tests/integration/conftest.py` của B (#100 việc 3) giữ mọi lượt kết thúc.

## Mutant sống: R02

Bỏ `.execution_options(populate_existing=True)` ở câu `SELECT ... FOR UPDATE` hàng tóm tắt trong `persist_summary`.

- Nếu session của worker đã nạp hàng tóm tắt **trước** câu khóa, trong cùng transaction, thì thiếu `populate_existing` làm SQLAlchemy giữ object cũ trong identity map. Khi đó worker so `content`/`ai_content` trên dữ liệu cũ dù đã khóa hàng.
- Trong 5 file test, `persist_summary` luôn chạy trên session chưa nạp hàng tóm tắt trong transaction hiện tại, nên chưa test nào tạo được ca đó.
- Có thể tương đương với cách worker gọi hàm hiện nay. Chưa có test hay lập luận nào chứng minh điều đó.
- Q05 của #97 cùng dạng, và B đã bắt được bằng một test nạp object trước khi khóa (`test_relocking_refreshes_a_meeting_loaded_after_the_idempotency_commit`).
- Giao B ngày 12-07 (việc 2): thêm test tương tự cho tóm tắt, hoặc chứng minh tương đương.

## Đóng góp của test C thêm hôm nay

R07 (đưa bước xóa về cách trước #100) bị 2 test bắt:

- **Test của B:** worker dừng trước câu DELETE, bản sửa đã commit.
- **Test của C (`bea74e5`):** bản sửa chưa commit, DELETE phải đợi khóa.

Hai test kiểm hai thứ tự khác nhau. Mỗi test một mình cũng đủ bắt R07.

## Lệnh

Chạy từ gốc repo, trên một worktree sạch:

```bash
DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55432/c_race \
python3 scripts/mutation_matrix.py docs/evidence/vt-018/mutation-2026-12-07/mutants-100.json --cwd backend \
  --tests tests/unit/test_persist_summary.py tests/integration/test_summary_edit_during_persist_postgres.py \
          tests/integration/test_summary_persist_runbook.py tests/integration/test_field_limits_postgres.py \
          tests/contract/test_error_codes.py \
  --out docs/evidence/vt-018/mutation-2026-12-07/01-reverse-100.json
```
