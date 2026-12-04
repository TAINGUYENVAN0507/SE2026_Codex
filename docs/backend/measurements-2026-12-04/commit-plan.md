# Kế hoạch 10 commit Member B ngày 2026-12-04

Nền `e0fee97`, nhánh `haquang`, theo `plan.md` mục 6.2 và phân công Đợt 23 sau hạn nộp.
Người dùng đã duyệt đúng bốn nhóm file dùng chung của việc 7, 8, 10 trong phiên này.
Người dùng đã duyệt kế hoạch dưới đây, tạo đúng 10 commit, push `haquang` và mở PR vào
`main` trong phiên này theo `rules/backend-only.md` mục 11.4. Không sửa lịch sử commit đã tồn tại.

Các file có nhiều phần thay đổi sẽ được đưa vào từng commit theo phần tương ứng; không
gom hai bản sửa độc lập vào một commit. Kiểm tra lại diff được stage và chạy test liên
quan trước từng commit. Chỉ ghi hash thật sau khi commit được tạo thành công.

| # | Message dự kiến | Thay đổi, file | Kiểm tra |
|---|---|---|---|
| 1 | `fix(backend): the worker locks the summary it rewrites and bumps its version, so a concurrent edit is kept (BE-10, BE-16)` | Phần khóa/version trong `backend/app/worker/persister.py`; fixture và test worker giữ khóa trước trong `backend/tests/integration/test_summary_edit_during_persist_postgres.py`; bốn ca version trong `backend/tests/unit/test_persist_summary.py`; `01-summary-red.log` | Test summary PostgreSQL và unit version; Ruff |
| 2 | `fix(backend): the worker only removes AI action items that are still unedited when it deletes them (BE-10, BE-16)` | Phần DELETE có điều kiện trong persister; test bản sửa commit trước worker (summary/action item) trong file integration trên; test giữ công việc AI đã sửa/người dùng tạo trong file unit trên; `02-action-item-red.log` | Hai kết nối PostgreSQL và unit persister; Ruff |
| 3 | `test(backend): lock tests carry their own deadline and fail fast when the lock timeout is removed (VT-018)` | `backend/tests/integration/conftest.py`: statement timeout độc lập của test; `backend/scripts/reverse_mutants.py`: hạn 90 giây/lượt và phục hồi nguyên byte; future có hạn trong `backend/tests/api/test_retry_meeting_job.py`, `test_upload_idempotency_rt07.py`, `backend/tests/unit/test_worker_queue.py` | Test khóa; ma trận có thời lượng từng lượt, kết quả lưu ở commit 4; Ruff |
| 4 | `test(backend): every non-equivalent reverse mutant of #97 is caught (VT-018)` | Ca identity map trong `backend/tests/integration/test_rerun_in_progress_postgres.py`; ca FileTooLargeError trong `backend/tests/integration/test_idempotency_payload_postgres.py`; `02-reverse-97-after-b.{json,log}`, `reverse-*.log` | Baseline không lỗi/skip; 7/7 KILLED; mỗi mutant dưới 120 giây |
| 5 | `test(backend): the meeting lock timeout counter is exported in multiprocess mode (BE-16, RE-018)` | `backend/tests/integration/test_lock_metrics_postgres.py`; `05-multiprocess.log` | Một timeout thật ở process request, ba process scrape đều thấy counter 1 |
| 6 | `test(backend): twenty concurrent segment edits on one meeting finish without a 500 and their lock waits are measured (RE-018, BE-16)` | `backend/scripts/measure_segment_contention.py`; kết quả trong `contention-4-process/`, `contention-4-process-waits/`; log `06-contention.log`, `06-contention-waits.log` | HTTP thật qua 4 process, 20 PATCH/20 segment cùng meeting; số mã HTTP, p50/p95, khoảng chờ quan sát qua pg_stat_activity, thời gian SQL lấy khóa và audit |
| 7 | `docs(contracts): summary and action item conflicts document that a rerun can bump the version (BE-16)` | Metadata trong `backend/app/api/v1/summary.py`, `action_items.py`; `backend/tests/contract/test_error_codes.py`; sinh `contracts/openapi.json`, `frontend/src/api/schema.d.ts` | Contract tests; OpenAPI --check; gen:api và typecheck frontend |
| 8 | `docs(adr): record how summary and action item edits survive a rerun (AD-018)` | `docs/adr/0004-meeting-status-during-reruns.md`: khóa summary, version, DELETE có điều kiện và phương án không chọn | Đối chiếu code và link test |
| 9 | `docs(backend): runbook entry for a summary edit lost to a rerun (RE-018, BE-19)` | Event sau commit trong persister; whitelist metadata trong `backend/app/core/logging.py`; `backend/tests/integration/test_summary_persist_runbook.py`; `docs/backend/BE-19.md`; `09-summary-runbook.log`, `runbook.json` | GET/PUT, SQL content/ai_content/version, event JSON không chứa canary, audit khớp nội dung hiện tại |
| 10 | `docs(tasks): record 2026-12-04 member B results (G0)` | `tasks/2026-12-04/member-b.md`; README, kế hoạch này, log/JSON gate và môi trường trong thư mục bằng chứng | Toàn backend PostgreSQL; skipped/xfailed/warning ghi số thật; Ruff check/format; OpenAPI --check; diff/privacy |

Việc 6 có cả thời gian câu `SELECT ... FOR UPDATE` (gồm chờ khóa và round-trip SQL) và
khoảng chờ thực quan sát qua `pg_stat_activity` (cận dưới do lấy mẫu cách ít nhất 2 ms).
Ghi rõ giới hạn này trong báo cáo; không suy diễn kết quả localhost thành benchmark Compose.
