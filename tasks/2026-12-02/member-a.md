# 2026-12-02 · Member A: tạo lại tóm tắt khi job đã có, trang chi tiết theo job đang chạy, đoạn thoại bị thay sau khi chạy lại, ba E2E trên API thật, a11y, ngưỡng coverage (Đợt 21, sau hạn nộp)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số commit:** 10.
- **Điều kiện bắt đầu:** #90 (B) và #92 (A) đã vào `main` (`6d6ae10`, `abe90c8`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Frontend: lint, format, typecheck, build; **392 passed / 62 file**, 0 skipped; `gen:api` không drift.
  - E2E trên API thật, PostgreSQL 16, worker fake, `--retries=0`, mỗi lượt một database mới: `summary_fail_once` 1 (spec mới của A), `summary_fail` 2, `upload` 2, `edit`, `summary-edit`, `delete`, `retention`, `missing-audio`, `export`, `transient_once` 1, `permanent` 1. Tổng 13 passed.
  - Backend 612 passed, 0 skipped, 0 xfailed, 0 warning.
- **Review #92 (C):** 4 việc đúng, đúng 5 commit. Hai ghi chú thành việc 1 và việc 2 hôm nay.
- **Review chéo:** B không review #92.
- **Hành vi mới của backend từ #90**, cần biết khi làm:
  - Cuộc họp `ready`/`partial` **giữ nguyên trạng thái** trong lúc chạy lại; job đang chạy xem qua `latest_job` của `GET /meetings/{id}`.
  - `PATCH` đoạn thoại và người nói trả **409 `JOB_ALREADY_ACTIVE`** khi job đang ghi lại transcript.
  - Chạy lại từ `asr` xóa đoạn thoại cũ và tạo đoạn mới (id mới).
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng.
- **Hạn:** mở PR trong ngày 12-02. Không phụ thuộc PR của B.

## Bước 0
```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**.

## Việc

### 1. [x] "Tạo lại tóm tắt" gặp 409 `JOB_ALREADY_ACTIVE` thì theo dõi job đang chạy (FE-12)
- **Vấn đề (review #92):** nếu đã có job đang chạy (tab khác vừa bấm, hoặc bấm khi trang chưa cập nhật), `POST /jobs` trả 409 kèm job đang hoạt động trong body lỗi; bảng tóm tắt hiện lỗi thay vì theo dõi job đó.
- **Sửa:** đọc job từ `error.details.job` của body 409 (`backend/app/api/v1/jobs.py`), theo dõi như job vừa tạo ở việc 1 ngày 12-01. Không gửi thêm `POST`.
- **Test MSW:** 409 có job `running` → không có lỗi, không có nút, đúng 1 `POST`; job `succeeded` → tóm tắt tự hiện.
- **Message:** `fix(frontend): a summary retry that finds a job already active follows that job instead of failing (FE-12)`
- **Commit:** `1f5d062`

### 2. [x] Không đọc được job đang theo dõi thì không kẹt ở "Đang tạo tóm tắt…" (FE-12, FE-20)
- **Vấn đề (review #92):** lỗi không tạm thời khi đọc job (ví dụ 404) giữ bảng ở skeleton cho tới khi bấm "Đọc lại tiến độ".
- **Sửa:** lỗi không tạm thời thì thôi theo dõi job, đọc lại tóm tắt và hiện câu lỗi an toàn; lỗi tạm thời (503, mạng) giữ cách lùi thời gian của `useJobQuery`.
- **Test MSW:** 404 → bảng tóm tắt hiện lại kèm thông báo; 503 rồi 200 → tiếp tục theo dõi, không hiện lỗi.
- **Message:** `fix(frontend): a summary retry stops following a job it can no longer read and shows the summary again (FE-12, FE-20)`
- **Commit:** `1e39db7`

### 3. [x] Trang chi tiết theo dõi job đang chạy dù cuộc họp vẫn `ready`/`partial` (FE-20)
- **Vấn đề:** `MeetingDetailPage` chỉ poll cuộc họp khi `queued`/`processing`. Từ #90, chạy lại không đổi trạng thái cuộc họp, nên khi job đó xong, transcript và tóm tắt trên trang vẫn là bản cũ tới khi tải lại.
- **Sửa:** poll khi `latest_job` còn `queued`/`running`/`retry_scheduled`; khi job kết thúc thì đọc lại cuộc họp, transcript và tóm tắt **một lần**.
- **Test MSW:** cuộc họp `ready`, job `running` rồi `succeeded`, transcript đổi: nội dung mới hiện ra không cần tải lại; không poll khi không có job đang chạy.
- **Message:** `fix(frontend): the meeting page follows an active rerun and reloads the transcript and summary when it ends (FE-20)`
- **Commit:** `c20e7a5`

### 4. [x] Đoạn thoại không còn sau khi chạy lại: báo rõ và tải lại transcript (FE-16, FE-20)
- **Vấn đề:** chạy lại từ `asr` thay toàn bộ đoạn thoại. Người dùng còn mở bản cũ mà lưu một đoạn thì `PATCH` trả 404 với câu chung.
- **Sửa:** 404 khi lưu đoạn hoặc người nói: báo "Transcript đã được xử lý lại" kèm nút tải lại transcript; giữ chữ đã gõ trong ô để người dùng chép lại.
- **Test MSW:** 404 → thông báo, chữ đã gõ còn nguyên, bấm tải lại thì hiện transcript mới.
- **Message:** `fix(frontend): saving a segment replaced by a rerun explains it and offers to reload the transcript (FE-16, FE-20)`
- **Commit:** `1a60a48`

### 5. [x] E2E trên API thật: sửa transcript trong lúc chạy lại bị 409 và giữ bản nháp (FE-16, FE-17)
- Kịch bản `slow`: upload, chờ `ready`, gọi `POST /meetings/{id}/jobs {"from_stage": "asr"}` bằng `page.request` (giao diện không có nút chạy lại toàn bộ).
- Trong lúc job chạy: sửa một đoạn → giao diện hiện câu của `JOB_ALREADY_ACTIVE`, chữ đã gõ còn nguyên, không mở hộp xung đột phiên bản.
- Job xong: trang hiện transcript mới (việc 3), không cần tải lại. Dọn trong `finally`; `--retries=0`; không đặt `E2E_MANUAL_WORKER`.
- **Message:** `test(frontend): e2e on the real API refuses a transcript edit during a rerun and keeps the draft (FE-16, FE-17)`
- **Commit:** `b7fa9d3`

### 6. [x] E2E trên API thật: upload dùng lại key với file khác (FE-05, FE-17)
- Từ #90 API trả 422 `IDEMPOTENCY_KEY_REUSED`. Chưa có E2E trên API thật cho nhánh này (việc 4 ngày 11-30 chỉ kiểm bằng MSW).
- **Kịch bản:** gửi upload với một key bằng `page.request`, rồi trên giao diện ép dùng **cùng key** cho file khác (qua route của Playwright chỉ đổi header, không đổi body). Lần đầu nhận 422 và câu trung tính; bấm gửi lại thì key mới, nhận 201, đúng 2 cuộc họp. Ghi rõ trong spec là route chỉ đổi header.
- **Message:** `test(frontend): e2e on the real API renews the upload key after 422 IDEMPOTENCY_KEY_REUSED (FE-05, FE-17)`
- **Commit:** `477c1e6`

### 7. [x] A11y cho các trạng thái mới (FE-16)
- `accessibility.spec.ts` (hoặc test axe tương đương) quét thêm: bảng tóm tắt đang theo dõi job, câu lỗi 409 khi sửa, thông báo của việc 4. 0 vi phạm `serious`/`critical`; trạng thái có `role="status"` hoặc `alert` phù hợp.
- **Message:** `test(frontend): accessibility checks cover the summary retry, refused edit and replaced segment states (FE-16)`
- **Commit:** `cecb524`

### 8. [x] Nâng ngưỡng coverage theo số đo thật (FE-16)
- Ngưỡng trong `vite.config.ts` vẫn là `lines 84.53, branches 79.11` từ ngày 11-10, trong khi gate 12-01 đo khoảng 88–89 % dòng, 84 % nhánh.
- Đặt ngưỡng bằng số đo sau việc 1–7 trừ 1 điểm (làm tròn xuống). Ghi số đo và ngưỡng mới trong `frontend/README.md`.
- **Message:** `test(frontend): raise the coverage thresholds to one point under the measured values (FE-16)`
- **Commit:** `efb6a0f`

### 9. [x] Kịch bản demo theo các trạng thái mới (FE-16)
- Cập nhật kịch bản demo (tài liệu FE-16 hoặc `docs/frontend/`) cho: tạo lại tóm tắt thành công, sửa bị từ chối khi đang chạy lại, upload dùng lại key. Mỗi bước ghi kịch bản fake cần đặt và spec E2E tương ứng.
- **Message:** `docs(frontend): demo script for summary retry, refused edits during a rerun and a reused upload key (FE-16)`
- **Commit:** `6fe5825`

### 10. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Gate: lint, format, typecheck, test, coverage, build, `gen:api` không drift. Ghi số passed, **skipped 0**.
- **Message:** `docs(tasks): record 2026-12-02 member A results (G0)`
- **Commit:** `commit này`

## Việc chung (không tính commit)

- [ ] **Review PR ngày 12-02 của B trong 18 giờ** kể từ lúc B mở, comment trên GitHub. Đang chờ: kiểm cuối lượt chưa có PR mở từ haquang (0). Không đánh dấu review xong; #90 cũ đã được C merge, không tính thay cho review PR mới.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.

## Kết quả local — 02/12/2026

- Bước 0: fast-forward vantuong theo main `48a5980`, đã có #90/#92 và phân công #93, không conflict. Đợt này 10 commit đúng phân công; không lấy nhánh Tài thay main.
- Việc 1: 409 có details.job active hợp lệ thì theo dõi id đó, không POST thêm. 1 ca đỏ trước sửa; nhóm hồi quy sau sửa 5 passed. Guard kiểm đúng meeting/status/id trước dùng.
- Việc 2: 3 ca MSW đỏ trước sửa cho 404/503/mạng. Sau sửa nhóm 15 passed: 404 thoát theo dõi, đọc summary và báo câu an toàn; lỗi tạm thời tự đọc lại, không hiện lỗi. Harness cần chờ thêm lượt query; lint phát hiện setState trực tiếp trong effect đã chuyển vào callback hoàn tất.
- Việc 3: RerunRefresh nhánh ready/job running đỏ trước sửa; sau sửa nội dung transcript/summary mới tự hiện, mỗi bản đọc đầu/cuối một lượt, không poll lúc rảnh. Dùng cache refresh theo job để không nhân đôi đọc kết quả giữa hai bảng. Nhóm UI hồi quy 19 passed.
- Việc 4: 3 ca text/gán speaker/đổi tên nhận 404 đỏ trước sửa; sau sửa giữ nháp, có thông báo/nút tải lại riêng transcript, nháp cũ còn sau đổi id. Nhóm hồi quy 19 passed.
- Việc 5: E2E `slow` trên API/PostgreSQL 16 thật, worker fake: lượt đỏ đã nhận 409/giữ nháp nhưng chưa thấy id mới khi job tạo ngoài tab. Sửa callback đọc meeting khi PATCH báo JOB_ALREADY_ACTIVE; lượt xanh **1 passed**, 0 điều hướng/pageerror, nháp cũ còn khi đoạn mới xuất hiện. Không chặn API, không manual worker.
- Việc 6: E2E upload key dùng lại **1 passed**: 201 ban đầu, UI nhận 422, giữ file/tên, bấm lại 201 với key mới và đúng byte; đúng 2 meeting. Route chỉ đổi header POST UI đầu, không đổi body/response. Lượt đầu sai assertion native input đã reset; đã sửa test, không sửa sản phẩm. Hai job kết thúc trước cleanup.
- Việc 7: Axe Chromium 1280px, bật contrast, **1 passed**, ba trạng thái **0 serious/critical**, role status/alert được kiểm. Đã sửa màu chữ hướng dẫn và lỗi reload 503 làm unmount editor; lượt cuối giữ nháp. Response tổng hợp để giữ trạng thái, không coi là E2E API thật hoặc chứng nhận WCAG/mobile/screen reader.
- Hồi quy summary_fail_once trên API thật **1 passed**, nội dung mới tự hiện không reload. Tổng ba lượt luồng API đúng đề và một lượt axe đều **0 skipped, retries=0**. Các lượt lỗi trước sửa/kiểm sai ghi riêng, không gộp thành pass.
- Việc 8: đo sau 1–7 lines **89.00%**, branches **84.93%**; `floor(số đo - 1)` ở phần trăm nguyên cho ngưỡng **88/83**, thay 84.53/79.11. Giữ include/exclude; coverage với ngưỡng mới đạt **401 passed/65 file, 0 failed/0 skipped**.
- Việc 9: kịch bản demo trong [demo-rerun-2026-12-02.md](../../docs/frontend/demo-rerun-2026-12-02.md), ghi fake/spec, bước mong đợi, giới hạn và dọn dữ liệu.
- Gate cuối: lint, typecheck, npm test, coverage, production build và gen:api đạt, API type không drift. npm test **401 passed/65 file, 0 failed/0 skipped**. Format sau cập nhật README đạt; lần đầu phát hiện EOL hai file, chạy Prettier lại không làm đổi diff source chuẩn hóa. [JSON gate/manifest](../../docs/evidence/final/frontend-gates-2026-12-02.json), [log gate](../../docs/evidence/final/frontend-gates-2026-12-02.log), [các lượt chuyển tiếp](../../docs/evidence/final/frontend-transitions-2026-12-02.log), [E2E](../../docs/evidence/final/frontend-e2e-2026-12-02.json).
- Docs FE-05/12/16/17/20, demo và README frontend đã cập nhật; không sửa README chung, backend/pipeline hay contract nguồn. Dữ liệu tổng hợp và owner/meeting được dọn trong finally, storage/container QA đã dọn; cổng 14173/18000 không listen, appdata phát triển 144/155 giữ nguyên trong từng lượt. Không chạy model thật.
- Hai ghi chú C trên #92 đã xử lý local ở việc 1/2; phản hồi bằng link commit/PR khi được phép push. Review PR mới của B đang chờ. Chưa push/mở PR đợt này, chưa có CI đợt này, không tự merge; hoàn tất tích hợp còn cần CI và nhóm trưởng merge.
