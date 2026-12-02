# 2026-12-01 · Member A: tạo lại tóm tắt báo đang chạy theo job, E2E nhánh tạo lại thành công, sửa bị từ chối khi đang chạy lại, câu lỗi key dùng lại (Đợt 20, sau hạn nộp)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số commit:** 5.
- **Điều kiện bắt đầu:** #89 (A) đã vào `main` (`176d1c0`). C chạy trên Linux trước khi merge (nhánh đã chứa `main` nên cây chạy thử chính là cây merge):
  - Frontend: lint, format, typecheck, build; **385 passed / 60 file**, 0 skipped.
  - E2E trên API thật, PostgreSQL 16, worker fake, `--retries=0`, mỗi lượt một database mới: `summary_fail` (`partial`, `expired-summary-retry`) 2 passed; `upload` (2), `edit`, `summary-edit` 4 passed; `delete`, `retention`, `missing-audio` 3 passed.
  - `main` sau merge giống hệt cây đã chạy (diff 0 dòng).
- **Review #89 (C):** 4 việc đúng, đúng 5 commit. Hai ghi chú thành việc 2 và việc 4 hôm nay.
- **Review chéo:** B không review #89. C review #89 muộn (quá 18 giờ).
- **#90 của B chưa merge:** C yêu cầu sửa vì hai điểm chặn (xem `member-b.md`). Một điểm chạm giao diện của A: sau khi bấm "Tạo lại tóm tắt", `GET /summary` của #90 vẫn trả `failed` trong lúc job mới đang chờ, nên nút hiện lại và tóm tắt mới không tự hiện. E2E hiện có không bắt được vì kịch bản `summary_fail` làm job mới luôn lỗi.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng.
- **Hạn:** mở PR trong ngày 12-01. Việc 2 cần kịch bản `summary_fail_once` trong PR của C (đã merge trước khi A bắt đầu); các việc khác không phụ thuộc PR của B.

## Bước 0
```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**.

## Việc

### 1. [x] "Tạo lại tóm tắt" theo dõi chính job vừa tạo, không chỉ dựa vào `GET /summary` (FE-12)
- **Vấn đề:** `RemoteSummary.tsx` sau khi `retrySummary` trả 202 chỉ `refetch` tóm tắt và poll khi `status === 'pending'`. Nếu API trả `failed` trong lúc job mới còn chờ (như #90 đang làm), nút "Tạo lại tóm tắt" hiện lại ngay, bấm nữa gặp 409 `JOB_ALREADY_ACTIVE`, và khi job xong tóm tắt không tự hiện.
- **Sửa:** giữ `id` của job trong response 202. Trong lúc job đó còn `queued`/`running`/`retry_scheduled`:
  - bảng tóm tắt báo đang tạo lại (dùng câu đang có cho `pending` nếu hợp), **không** hiện nút "Tạo lại tóm tắt";
  - poll job bằng hook đang có (`useJobQuery`), không thêm vòng poll riêng.
  - Khi job kết thúc (`succeeded` hoặc `failed`) thì đọc lại tóm tắt và cuộc họp một lần.
- **Test MSW** (red trước, green sau):
  - `GET /summary` trả `failed` suốt lúc job `running`, rồi `ready` khi job `succeeded`: không có nút trong lúc chạy, nội dung tóm tắt tự hiện sau khi job xong, đúng **1** `POST /jobs`.
  - Job mới `failed`: nút hiện lại, tóm tắt vẫn báo lỗi.
- **Message:** `fix(frontend): a summary retry follows its own job and hides the retry button until that job ends (FE-12)`
- **Commit:** `cb9795a`

### 2. [x] E2E trên API thật: tạo lại tóm tắt **thành công** hiện nội dung mà không cần tải lại (FE-12, FE-17)
- C thêm kịch bản fake `summary_fail_once` ngày 12-01 (`pipeline/meeting_pipeline/fake/stages.py`): job tóm tắt đầu của cuộc họp lỗi `LLM_REQUEST_INVALID`, job chạy lại thành công.
- **Spec mới** (ví dụ `e2e/flows/summary-retry-success.spec.ts`):
  - Upload, chờ cuộc họp `partial`, bảng tóm tắt có nút "Tạo lại tóm tắt".
  - Bấm nút: request `POST /jobs` nhận 202 với `from_stage: summarize`; trong lúc job chạy **không** có nút "Tạo lại tóm tắt".
  - Nội dung tóm tắt hiện ra **không cần reload**; `GET /summary` trả `ready`, cuộc họp `ready`.
- Thêm `summary_fail_once: ['flows/summary-retry-success.spec.ts']` vào `playwright.config.ts` và `summary_fail_once` vào `matrix.scenario` của `.github/workflows/e2e.yml`.
- Chạy 1 lượt với `FAKE_SCENARIO=summary_fail_once`, `--retries=0`, không đặt `E2E_MANUAL_WORKER`. Dọn dữ liệu trong `finally`. Ghi kết quả JSON như các spec trước.
- **Message:** `test(frontend): e2e on the real API shows the new summary after a successful retry without a reload (FE-12, FE-17)`
- **Commit:** `13064e6`

### 3. [x] Sửa transcript hoặc tên người nói bị từ chối vì đang chạy lại: giữ bản nháp, báo đúng lý do (FE-16, FE-20)
- **Bối cảnh:** C tái hiện ngày 12-01 trên PostgreSQL: khi job chạy lại từ `asr` đang chờ, `PATCH` đoạn thoại hoặc người nói vẫn trả 200 rồi bị worker ghi đè. B được giao trả **409 `JOB_ALREADY_ACTIVE`** cho các `PATCH` đó (việc 3 của B). Mã này đã có trong `contracts/error_codes.md`.
- **Kiểm (MSW, theo contract):** sửa nội dung đoạn, đổi người nói của đoạn, đổi tên người nói nhận 409 `JOB_ALREADY_ACTIVE`:
  - không mở hộp xung đột phiên bản (chỉ dành cho `VERSION_CONFLICT`);
  - hiện câu của `JOB_ALREADY_ACTIVE`, giữ nguyên chữ đã gõ, không tăng `version`;
  - bấm lưu lại sau khi MSW trả 200 thì thành công.
- Nếu đã xanh sẵn thì chỉ thêm test, ghi rõ "xanh sẵn" như ngày 11-30; nếu đỏ thì sửa.
- **Message:** `test(frontend): transcript and speaker edits refused with 409 JOB_ALREADY_ACTIVE keep the draft and explain why (FE-16, FE-20)`
- **Commit:** `3ae861e`

### 4. [x] Câu của `IDEMPOTENCY_KEY_REUSED` không chỉ nói về tải lên (FE-16, FE-05)
- **Vấn đề (review #89):** `errors.ts` ghi "Yêu cầu tải lên bị trùng với nội dung khác". #90 trả cùng mã cho `POST /meetings/{id}/jobs`.
- **Sửa:** câu trung tính, không lộ chữ backend, vẫn nhắc người dùng gửi lại. Upload vẫn đổi key như việc 4 ngày 11-30.
- **Test:** `errorCoverage.test.ts` và test upload của việc 4 ngày 11-30 vẫn xanh; thêm ca đọc câu mới.
- **Message:** `fix(frontend): the IDEMPOTENCY_KEY_REUSED message fits uploads and job reruns (FE-16, FE-05)`
- **Commit:** `0f1e37e`

### 5. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Gate: lint, format, typecheck, test, coverage, build, `gen:api` không drift. Ghi số passed, **skipped 0**.
- **Message:** `docs(tasks): record 2026-12-01 member A results (G0)`
- **Commit:** `commit này`

## Việc chung (không tính commit)

- [ ] **Review PR của B (#90, phần sửa ngày 12-01) trong 18 giờ** kể từ lúc B push, comment trên GitHub. Đối chiếu việc 1 và việc 3 của A với việc 1 và việc 3 của B. **Đang chờ bản sửa:** kiểm lại GitHub hôm nay, head vẫn `6c6d6f7`, chưa có commit cập nhật được giao ngày 01/12. Không đánh dấu review hoàn thành và không thay code backend.
- Trả lời từng điểm review (nếu có) trên PR, ghi commit sửa.


## Kết quả local — 01/12/2026

- Bước 0: đã fetch và đồng bộ main `5cd292a` (gồm #89 và #91), không lấy code nhánh Tài thay main; không conflict. Làm trên `vantuong`.
- Việc 1: `SummaryRetryJob.test.tsx` 2 đỏ trước sửa do nút tạo lại hiện trong lúc job active; sau sửa nhóm 5 file 19 passed. Kiểm StrictMode, queued/running/retry_scheduled, cả succeeded và failed, một POST, một lần đọc kết quả terminal và ngừng poll. Sau việc 1 toàn bộ 387 passed/61 file, 0 skipped.
- Việc 2: E2E API/PostgreSQL 16 thật, worker fake tự bật, không E2E_MANUAL_WORKER, retries=0. `summary_fail_once`: **1 passed**; một POST 202/from_stage summarize, job active ẩn nút, summary/meeting ready, nội dung tự hiện, 0 reload/pageerror. Hồi quy `summary_fail` (partial + expired-summary-retry): **2 passed**. Tất cả 0 skipped, dữ liệu tổng hợp và dọn trong finally.
- Việc 3: **3 test xanh sẵn**, chỉ thêm test và docs, không sửa sản phẩm. 409 JOB_ALREADY_ACTIVE cho text/gán speaker/đổi tên: giữ chữ đã gõ, không tăng version, không hiện hộp VERSION_CONFLICT; thao tác chủ động tiếp theo nhận 200 mới lưu. Dropdown gán speaker lưu ngay, thử lại bằng chọn lại. Toàn bộ sau thêm test 390 passed/62 file. Harness được sửa theo React purity sau lint, không nhầm thành lỗi sản phẩm.
- Việc 4: câu IDEMPOTENCY_KEY_REUSED dùng chung upload/job, không lộ message thô. Hai ca đỏ trước sửa; nhóm errorCoverage/BusyUpload sau sửa **57 passed**. Upload vẫn giữ đúng File, khóa mới khi bấm lại và không tự chuyển trang sau lỗi.
- Gate cuối: lint, format, typecheck, test, coverage, build và gen:api **đều đạt**, API schema không drift. Test và coverage **391 passed/62 file, 0 failed, 0 skipped**. Lines **88.90%**, branches **84.27%**; giữ ngưỡng 84.53/79.11. Lượt format đầu lỗi ngắt dòng errors.ts đã sửa bằng Prettier và kiểm lại đạt. Chi tiết lệnh/kết quả/manifest ở [JSON](../../docs/evidence/final/frontend-gates-2026-12-01.json), [log gate](../../docs/evidence/final/frontend-gates-2026-12-01.log), [các lượt chuyển tiếp](../../docs/evidence/final/frontend-transitions-2026-12-01.log).
- Docs FE-05/12/16/17/20 và README frontend đã cập nhật; không sửa README chung. [E2E](../../docs/evidence/final/frontend-summary-retry-success-2026-12-01.json) chỉ chứa trạng thái/số đếm. Không sửa backend/pipeline/contract nguồn.
- Appdata phát triển giữ nguyên tập thư mục 144 audio/155 artifacts; storage E2E và container QA đã dọn, cổng 14173/18000 không còn listen. Không chạy model thật; worker fake chỉ kiểm luồng.
- Hai ghi chú C trên #89 đã được xử lý local bằng việc 2 (`13064e6`) và việc 4 (`0f1e37e`). Sẽ gắn link commit/PR để phản hồi khi được phép push; hiện chưa công bố các commit này.
- Phần FE đã kiểm xong local; **review chéo phần sửa #90 còn chờ B push**. Chưa push, chưa mở PR đợt này, chưa có CI cho đợt này; không tự merge. Theo DoD, hoàn tất tích hợp cần CI và nhóm trưởng merge sau đó.
