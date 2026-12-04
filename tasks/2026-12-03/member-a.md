# 2026-12-03 · Member A: danh sách cuộc họp báo đang xử lý lại, poll theo job, 503 khi chờ khóa, E2E danh sách, chạy lặp E2E mới (Đợt 22, sau hạn nộp)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:** #95 (B) và #94 (A) đã vào `main` (`1f7bd98`, `f126de2`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Frontend: lint, format, typecheck, build; **401 passed / 65 file**, 0 skipped; `gen:api` không drift. Coverage dòng 89,00 %, nhánh 84,93 % (ngưỡng mới 88 / 83).
  - E2E trên API thật, PostgreSQL 16, worker fake, `--retries=0`, mỗi lượt một database mới: `slow` 30 (gồm ba spec mới của A), `permanent` 1, `transient_once` 1, `summary_fail` 2, `summary_fail_once` 1. Tổng 35 passed.
  - Backend 625 passed, 0 skipped, 0 xfailed.
- **Review #94 (C):** approve, 10 việc đúng đề, đúng 10 commit. C review muộn (20,9 giờ).
- **Review chéo:** B không review #94.
- **Thay đổi backend từ #95** cần biết khi làm:
  - `MeetingOut` (danh sách `GET /meetings`) có thêm `latest_job_status` (nullable, cùng tập giá trị với `JobOut.status`).
  - `GET /summary` trả `pending` khi cuộc họp có **bất kỳ** job đang hoạt động.
  - B được giao hôm nay: `PATCH` đoạn thoại, người nói và `POST /jobs` trả **503 `SERVICE_UNAVAILABLE` kèm `Retry-After`** khi chờ khóa quá hạn (việc 3, 7 của B). Kiểm theo contract bằng MSW, không chờ PR của B.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng ngoài việc 1.
- **Hạn:** mở PR trong ngày 12-03.

## Bước 0
```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**.

## Việc

### 1. [x] Danh sách báo cuộc họp đang được xử lý lại (FE-20)
- **Vấn đề:** từ #90, cuộc họp `ready`/`partial` giữ nguyên trạng thái trong lúc chạy lại. `MeetingListPage.tsx` chỉ nhìn `status`, nên danh sách vẫn hiện "Đã hoàn thành" hoặc "Hoàn thành một phần" trong lúc job chạy lại.
- **Sửa:** `latest_job_status` là `queued`/`running`/`retry_scheduled` mà `status` là `ready`/`partial` thì hiện nhãn "Đang xử lý lại" bằng chữ (không chỉ màu). Giữ nhãn cũ khi không có job đang chạy.
- **Test MSW:** `ready` + `running` → nhãn mới; `ready` + `succeeded` → nhãn cũ; `latest_job_status: null` → nhãn cũ.
- **Message:** `fix(frontend): the meeting list shows a meeting that is being processed again (FE-20)`

### 2. [x] Danh sách poll khi có job đang chạy lại, dừng khi xong (FE-20)
- **Vấn đề:** `useMeetingsQuery.ts` chỉ poll khi có cuộc họp `queued`/`processing`.
- **Sửa:** poll cả khi một dòng có `latest_job_status` đang hoạt động; dừng khi không còn.
- **Test MSW:** đếm số `GET /meetings`: có poll khi `running`, nhãn đổi sau khi MSW trả `succeeded`, rồi không gọi thêm.
- **Message:** `fix(frontend): the meeting list keeps polling while a rerun is active and stops after (FE-20)`

### 3. [x] 503 `SERVICE_UNAVAILABLE` khi sửa: giữ bản nháp, cho thử lại (FE-16, FE-20)
- **Kiểm (MSW, theo contract):** sửa nội dung đoạn, đổi người nói của đoạn, đổi tên người nói, "Tạo lại tóm tắt" nhận 503 `SERVICE_UNAVAILABLE` kèm `Retry-After: 2`:
  - hiện câu bận an toàn, giữ chữ đã gõ, không mở hộp xung đột phiên bản, không tăng `version`;
  - bấm thử lại sau khi MSW trả 200 thì thành công, đúng một request mỗi lần bấm.
- Xanh sẵn thì chỉ thêm test, ghi "xanh sẵn"; đỏ thì sửa.
- **Message:** `test(frontend): edits and summary retries answered 503 while the meeting is locked keep the draft and can be retried (FE-16, FE-20)`

### 4. [x] E2E trên API thật: danh sách báo đang xử lý lại rồi tự về "Đã hoàn thành" (FE-17, FE-20)
- Kịch bản `slow`: upload, chờ `ready`, gọi `POST /meetings/{id}/jobs {"from_stage": "summarize"}` bằng `page.request`, mở danh sách: thấy "Đang xử lý lại"; job xong thì nhãn về như cũ **không cần tải lại**.
- Dọn trong `finally`; `--retries=0`; không đặt `E2E_MANUAL_WORKER`. Thêm spec vào `slow` trong `playwright.config.ts`.
- **Message:** `test(frontend): e2e on the real API shows a rerun in the meeting list until the job ends (FE-17, FE-20)`

### 5. [x] A11y nhãn mới (FE-16)
- Quét axe danh sách có nhãn "Đang xử lý lại": 0 vi phạm `serious`/`critical`; tương phản màu đạt; nhãn đọc được bằng trình đọc màn hình.
- **Message:** `test(frontend): accessibility checks cover the rerun label in the meeting list (FE-16)`

### 6. [x] Chạy lặp các spec E2E mới, không flaky (FE-17, VT-018)
- Chạy `rerun-edit-refused`, `upload-reused-key`, `rerun-states-accessibility` (từ #94) và spec của việc 4 với `--repeat-each=10 --retries=0` trên API thật. Ghi số pass/fail, thời gian vào JSON như các lần trước.
- Có lần fail: tìm nguyên nhân, sửa spec (chờ theo điều kiện thay vì thời gian), chạy lại 10 lần.
- **Message:** `test(frontend): the rerun and reused key e2e specs pass 10 runs each on the real API (FE-17, VT-018)`

### 7. [x] Bộ lọc "Đang xử lý" và cuộc họp đang chạy lại (FE-20)
- Bộ lọc `processing` gửi `status=processing` lên API, nên cuộc họp `ready` đang chạy lại **không** hiện trong bộ lọc này. Ghi rõ hành vi trong `docs/frontend/FE-20.md` và thêm test MSW khẳng định nó (không đổi API).
- **Message:** `docs(frontend): the processing filter lists meetings by status, not reruns, and a test pins it (FE-20)`

### 8. [x] Kịch bản demo: danh sách khi chạy lại (FE-16)
- Bổ sung `docs/frontend/demo-rerun-2026-12-02.md` (hoặc bản ngày 12-03): bước xem danh sách trong lúc chạy lại, kịch bản fake cần đặt, spec E2E tương ứng.
- **Message:** `docs(frontend): demo script covers the meeting list during a rerun (FE-16)`

### 9. [x] Coverage sau việc 1–7 (FE-16)
- Đo lại; nếu số đo trừ 1 điểm (làm tròn xuống) cao hơn ngưỡng hiện tại (88 / 83) thì nâng, ngược lại giữ. Ghi số đo và ngưỡng trong `frontend/README.md`.
- **Message:** `test(frontend): coverage after the meeting list rerun work, thresholds one point under the measure (FE-16)`

### 10. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Gate: lint, format, typecheck, test, coverage, build, `gen:api` không drift. Ghi số passed, **skipped 0**.
- **Message:** `docs(tasks): record 2026-12-03 member A results (G0)`

## Việc chung (không tính commit)

- **Review PR ngày 12-03 của B trong 18 giờ** kể từ lúc B mở, comment trên GitHub.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.


## Kết quả thực hiện — Member A

Đồng bộ origin/main 0dd3158 trước triển khai. Đúng 10 commit theo phân công (commit cuối là bản ghi này), chưa push/mở PR, không merge.

| Việc | Commit | Kết quả |
| --- | --- | --- |
| 1 | `874d0f3bf718e5f45ce5e3227ee4ddf84ed7abf6` | Nhãn chạy lại ready/partial theo job active; 6 tổ hợp. |
| 2 | `40e4edfc7251491c6a7bfee9b0d12bc1b288fea9` | Poll 5 giây, nhãn tự đổi và dừng GET sau terminal. |
| 3 | `7a0fe9770de240281d0b7e2fcf1e884cd035ccb0` | 4 ca 503/Retry-After:2 xanh sẵn; giữ nháp/version, thử lại chủ động. |
| 4 | `c2ca4f7e06cd12484c774daf68473d76edead959` | E2E danh sách trên API/PostgreSQL thật, không reload. |
| 5 | `a9c82f5f50435de5b7cda64d11f4436eec46724e` | Axe 4 trạng thái 0 serious/critical; accessible description. |
| 6 | `de3e50b3133474082ba32ddc6cbbb48646feee75` | 4 spec × 10: 40 passed, 0 failed/skip/flaky, retries=0. |
| 7 | `38c619cf51a897706f2c63e6bfabc3f6cb942d27` | Bộ lọc status=processing loại ready rerun; MSW kiểm; không đổi API. |
| 8 | `3ab6384ea6d7418087c78f901cedc310491f503e` | Demo bổ sung bước danh sách và phân biệt response thật/tổng hợp. |
| 9 | `784e6aa60f7bbdee2532e1e9eb8594a86fb12e61` | 413 test/67 file; coverage 89.01/85.08, ngưỡng 88/84. |
| 10 | commit này | Tick/hash và gate tổng. |

Gate: lint, format, typecheck, test, coverage với ngưỡng mới, build, gen:api không drift đều đạt. **413 passed / 67 file, 0 skipped**. Coverage lines 89,01%, branches 85,08%; floor(số đo−1) giữ lines 88 và nâng branches lên 84. Không thay include/exclude.

E2E slow 4 spec × 10 = 40 passed, 0 failed/skipped/flaky, retries=0; không manual worker. Axe dùng response tổng hợp, 4 trạng thái × 10 lượt 0 serious/critical, không thay kiểm screen reader vật lý. Owner/meeting/storage/container QA đã dọn; appdata phát triển 144/155 không đổi. Pipeline fake không đo chất lượng AI.

Review chéo B #97 tại f5a8287 đã đăng COMMENTED lúc 18:36 ngày 03/12 (trong 18 giờ), 69 test PostgreSQL chọn đạt, 0 skip/xfail; không dùng thay full suite B. [Review đã đăng](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/97#pullrequestreview-6168956946), [báo cáo](../../docs/frontend/reviews/PR-97-2026-12-03.md). Không approve/merge.

Bằng chứng: [gate](../../docs/evidence/final/frontend-gates-2026-12-03.json), [40 lượt](../../docs/evidence/final/frontend-rerun-repeat-2026-12-03.json), [coverage](../../docs/frontend/coverage-2026-12-03.json). Các lượt đỏ nhãn/poll, lỗi bộ chọn a11y, fixture/type và format được ghi trong gate; log UTF-8 giữ tại SE-local/se-day22, ngoài repo. Chưa có CI PR của đợt này vì chưa push.
