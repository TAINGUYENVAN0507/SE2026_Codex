# 2026-12-07 · Member A: lưu được bản nháp công việc sau 409 và tải lại, xem bản mới của công việc trước khi quyết định, E2E hai tab trên API thật (Đợt 24, sau hạn nộp)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:** #100 (B) và #101 (A) đã vào `main` (`e86da93`, `13a8c8e`). C gộp hai PR với `main` `e0fee97` rồi chạy trên Linux trước khi merge:
  - Frontend: lint, format, typecheck, build; **423 passed / 70 file**, 0 skipped; `gen:api` không drift. Coverage dòng 89,59 %, nhánh 85,21 % (ngưỡng 88 / 84).
  - E2E trên API thật, PostgreSQL 16, worker fake, `--retries=0`, mỗi lượt một database mới: `slow` 32 (gồm `summary-edit-rerun`), `permanent` 1, `transient_once` 1, `summary_fail` 2, `summary_fail_once` 1. Tổng **37 passed**.
  - Backend 653 passed, 0 skipped, 0 xfailed.
  - `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Review #101 (C):** approve, 10 việc đúng đề, đúng 10 commit. Một lỗi trải nghiệm thành việc 1 hôm nay.
- **Review chéo:** A review #100 sau 21,0 giờ (quá hạn 18 giờ). B không review #101. C review #101 sau 48,6 giờ (không ai review hay merge trong 12-05 và 12-06).
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng.
- **Hạn:** mở PR trong ngày 12-07. Không phụ thuộc PR của B.

## Bước 0
```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**.

## Việc

### 1. [x] Lưu được bản nháp công việc sau 409 và tải lại (FE-12, FE-16)
- **Commit:** `badd3b445e21f6fd7481f3cb92d8339b3db190bb`.
- **Lỗi (C, review #101, đã chạy thử trên cây gộp):** công việc **vẫn còn** (cùng id) nhưng đã được sửa ở nơi khác lên version 2. Lưu → 409 → "Tải lại danh sách công việc" → bản nháp còn, nhưng lần Lưu sau vẫn gửi `version: 1` (`editingItem` giữ bản cũ) nên 409 lại hiện. Chỉ thoát được bằng Hủy rồi gõ lại.
- **Test:** `frontend/src/features/meetings/TaskConflictReload.test.tsx` của C, đang `it.fails`. Test chấp nhận cả hai cách: nút "Tiếp tục với bản nháp" (như tóm tắt ở #101 việc 4), hoặc lần lưu sau khi tải lại dùng version mới.
- **Sửa:** khuyến nghị làm giống tóm tắt (có xác nhận, không tự đổi version khi chỉ tải lại). Công việc bị thay bằng id mới vẫn giữ cách của #101 (không tự áp lên id mới).
- **Bỏ `.fails`.** Thêm một ca: sau khi tải lại mà **không** bấm tiếp tục, bấm Lưu không gửi PATCH với version mới (nếu chọn cách có xác nhận).
- **Message:** `fix(frontend): a task draft can be saved after a conflict once the user has seen the newer task (FE-12, FE-16)`

### 2. [x] Hộp thoại 409 của công việc cho xem bản hiện tại (FE-12, FE-16)
- **Commit:** `415a3b7ae9cf12a454ab315b77a7e4f1e862f248`.
- 409 `VERSION_CONFLICT` của công việc có `details.current` (contract #100 việc 7). Hộp thoại hiện mô tả, người phụ trách, hạn của bản hiện tại cạnh bản nháp, như "Xem bản mới" của tóm tắt.
- Không hiện nội dung `message` của server (giữ canary như test #101).
- **Test (MSW):** 409 có `details.current` → hiện đúng ba trường; 409 không có `details.current` → vẫn có nút tải lại, không lỗi.
- **Message:** `fix(frontend): the task conflict dialog shows the current task next to the draft (FE-12, FE-16)`

### 3. [x] E2E trên API thật: hai tab sửa cùng một công việc (FE-12, FE-17)
- **Commit:** `05cf258781e92a7521d6274ccbe154ff89a8698b`.
- Hai `browserContext` cùng tài khoản. Tab 1 sửa và lưu công việc. Tab 2 (đang mở form với bản cũ) lưu → 409 → xem bản mới → tiếp tục với bản nháp → lưu được; tải lại trang thấy bản của tab 2, `version` 3.
- Thêm vào nhóm `slow` trong `playwright.config.ts`. `--retries=0`.
- **Message:** `test(frontend): e2e on the real API, two tabs edit the same task and the second keeps its draft through the conflict (FE-12, FE-17)`

### 4. [x] E2E trên API thật: hai tab sửa cùng tóm tắt (FE-12, FE-17)
- **Commit:** `8a7d1405e9b66d9d51a563a4c92ed7c6ecb77b99`.
- Như việc 3 cho tóm tắt: tab 2 nhận 409, "Xem bản mới" hiện đúng bản của tab 1, "Tiếp tục với bản nháp" rồi lưu được.
- **Message:** `test(frontend): e2e on the real API, two tabs edit the summary and the second sees the newer summary before saving (FE-12, FE-17)`

### 5. [x] a11y của hai hộp thoại xung đột (FE-16)
- **Commit:** `552d9b5f92cd250ed93826225dfda90722d1b472`.
- axe không có vi phạm khi mở hộp thoại 409 của tóm tắt và của công việc (trong E2E hoặc test DOM).
- Tiêu điểm: mở hộp thoại thì vào nút đầu tiên; đóng ("Để sau") thì về nút Lưu. Kiểm bằng test.
- **Message:** `test(frontend): the summary and task conflict dialogs pass axe and return focus to the save button (FE-16)`

### 6. [x] Chạy lặp hai E2E mới 10 lần (FE-17, VT-018)
- **Commit:** `1cc5839eb38645a5fd2d949a92d27790012aedb4`.
- Mỗi spec của việc 3, 4 chạy 10 lượt liên tiếp, `--retries=0`, mỗi lượt một database mới. Ghi số passed, failed, flaky.
- **Message:** `test(frontend): the two-tab task and summary e2e specs pass 10 runs each (FE-17, VT-018)`

### 7. [x] Bản nháp công việc cũ còn khi tải lại trang? (FE-12)
- **Commit:** `9ca243a9f82bbb68379def18ab5f4a7ed9f54d60`.
- Hiện bản nháp chỉ ở trong state React. Kiểm và ghi rõ trong FE-12: tải lại trang (F5) khi đang có hộp thoại 409 thì bản nháp mất hay còn. Nếu mất, thêm cảnh báo `beforeunload` khi có bản nháp chưa lưu (tóm tắt và công việc), có test.
- **Message:** `fix(frontend): warn before leaving the page with an unsaved summary or task draft (FE-12)`

### 8. [x] Kịch bản demo và tài liệu FE-12, FE-16 (FE-16)
- **Commit:** `3bad9701d1cec1c76941928f794fcdcf76d7b395`.
- Demo: hai tab sửa cùng công việc, cùng tóm tắt; ghi từng bước, thời gian thật.
- **Message:** `docs(frontend): demo script for two tabs editing the same task and summary (FE-16)`

### 9. [x] Coverage sau việc 1–7 (FE-16)
- **Commit:** `1fa985f0116b81eec3273585b2cf84bc99e5a66e`.
- Ghi số đo; ngưỡng không hạ.
- **Message:** `test(frontend): coverage after the task conflict and two-tab fixes (FE-16)`

### 10. [x] Tick, hash (G0)
- **Commit:** commit này.
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Gate: lint, format, typecheck, test, coverage, build, `gen:api` không drift. Ghi số passed, **skipped 0**.
- **Message:** `docs(tasks): record 2026-12-07 member A results (G0)`

## Việc chung (không tính commit)

- **Review PR ngày 12-07 của B trong 18 giờ** kể từ lúc B mở, comment trên GitHub.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.

## Kết quả local — 07/12/2026

- Đồng bộ origin/main `f87ad49` trước sửa; đúng 10 commit theo phân công, commit G0 này tự ghi “commit này”. Chỉ FE/docs/task A, không sửa README chung hoặc code B/C.
- Lint, format, typecheck, npm test, coverage và production build đạt. **435 passed / 73 file, 0 failed/skipped/expected-failure**; bỏ it.fails của C và giữ test thành ca bình thường. Sinh API lại không drift.
- Coverage dòng **89,91% (1471/1636)**, nhánh **85,29% (1525/1788)**; ngưỡng giữ **88/84**, không đổi include/exclude.
- Hai E2E mới: **20 passed, 0 failed/flaky/skipped**, retries=0, mỗi spec 10/10 trên **10 database mới**, tổng 901.05 giây kể cả dựng/dọn stack. API/PostgreSQL thật, worker/pipeline fake, không intercept response. Version 1 → 2 → 409 → xem/xác nhận → 3, reload đúng; focus/axe desktop/mobile và cảnh báo F5 đều được kiểm.
- Nháp chỉ ở React state; đồng ý rời/F5 thì mất. Cảnh báo chỉ khi đã thay đổi, bỏ khi lưu/Hủy/unmount; không bảo đảm mọi điều hướng SPA/đóng app mobile. [Demo và giới hạn](../../docs/frontend/demo-two-tabs-2026-12-07.md).
- Đã dọn owner/meeting/context, storage và container QA từng vòng; tập tên thư mục appdata audio/artifacts 144/155 không đổi, không coi là kiểm hash toàn bộ nội dung.
- **Review chéo đã xong:** [COMMENT PR #103](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/103#pullrequestreview-6222859490) tại `2c98289`, 21:17:05 Asia/Saigon, sau mở 30 phút 29 giây, trong hạn 18 giờ. Kiểm độc lập 33 backend test/PostgreSQL và 83 consumer test trên snapshot riêng, không skip; Ruff/OpenAPI đạt, CI 20 check xanh tại head được review. Không approve/merge. [Báo cáo review](../../docs/frontend/reviews/PR-103-2026-12-07.md).
- Chưa có PR mới của A nên chưa có phản hồi review cần trả lời trong đợt này. Chưa push/mở PR hoặc merge; chờ chủ nhánh cho phép bước xuất bản. Không gán CI của B thành CI của A.
- [Gate và bằng chứng](../../docs/evidence/final/frontend-gates-2026-12-07.json), [số đo coverage](../../docs/frontend/coverage-2026-12-07.json). Log UTF-8/capture đầy đủ ngoài repo ở SE-local/se-day24.
