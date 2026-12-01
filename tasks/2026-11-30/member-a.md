# 2026-11-30 · Member A: tạo lại tóm tắt sau khi audio hết hạn trên API thật, số giây chờ khi máy chủ bận ở các màn sửa, cuộc họp còn transcript mà lần chạy lại thất bại, key bị dùng lại (Đợt 19, sau hạn nộp)

- **Người làm:** A (`@mactuongmvt`), nhánh `vantuong`.
- **Số commit:** 5.
- **Điều kiện bắt đầu:** #86 (B) và #87 (A) đã vào `main` (`6bf1f6d`, `e9e8816`). C gộp hai PR với `main` rồi chạy trên Linux trước khi merge:
  - Backend trên PostgreSQL 16: 593 passed, 0 skipped, 0 xfailed, **0 warning**.
  - Frontend: lint, format, typecheck, 377 passed, build, `gen:api` không drift.
  - E2E `missing-audio`, `upload` (2), `retention`, `summary-edit`, `export`, `delete-account` trên API thật: đạt. Không có `backend/appdata` trong worktree sạch.
- **Review #87 (C):** 4 việc đúng, đúng 5 commit. Hai ghi chú thành việc 1 và việc 2 hôm nay.
- **Review chéo:** A review #86 sau 3,1 giờ, trong hạn, đăng trên GitHub. B chưa review #87.
- **Phạm vi:** sau hạn nộp 11-14. Chỉ sửa lỗi, thêm test và bằng chứng; không thêm tính năng.
- **Hạn:** mở PR trong ngày 11-30. Không phụ thuộc PR của B.

## Bước 0
```bash
git checkout vantuong && git fetch origin && git merge origin/main
```

Log ghi **UTF-8**.

## Việc

### 1. [x] E2E trên API thật: "Tạo lại tóm tắt" vẫn chạy khi audio đã hết hạn (FE-19, FE-12)
- Từ #86, `POST /meetings/{id}/jobs` trả 410 hoặc 404 cho mọi stage cần audio. Đường duy nhất còn cho chạy lại sau khi audio hết hạn là `from_stage: summarize`, chính là nút "Tạo lại tóm tắt". Hiện chưa có E2E nào chứng minh nút đó không bị chặn.
- **Kịch bản** (spec mới, thêm vào ca `summary_fail` của `playwright.config.ts`, cạnh `partial.spec.ts`):
  - Upload, chờ cuộc họp `partial`.
  - `expireSyntheticAudio` (`e2e/backend-fixtures.ts`) làm audio hết hạn.
  - Tải lại trang: player báo "Audio đã hết hạn lưu trữ", transcript đọc được.
  - Bấm "Tạo lại tóm tắt": request `POST /jobs` nhận **202** (không phải 410), transcript vẫn đọc được sau khi job mới kết thúc. Trong kịch bản `summary_fail` job mới cũng lỗi; chỉ kiểm request được nhận và giao diện không mất transcript.
- Chạy 1 lượt với `FAKE_SCENARIO=summary_fail`, `--retries=0`, không đặt `E2E_MANUAL_WORKER`. Dọn dữ liệu trong `finally`.
- **Message:** `test(frontend): e2e on the real API retries a failed summary after the audio expired and keeps the transcript (FE-19, FE-12)`
- **Commit:** `e98d111`

### 2. [x] Các màn sửa báo 503 mà không có số giây chờ (FE-16, AD-018; P3 của C trên #87)
- Sửa đoạn thoại, đổi tên người nói, lưu và tạo lại tóm tắt, thêm/sửa/đánh dấu/xóa công việc, đổi tên cuộc họp, xóa cuộc họp đều hiện `cause.message` ("Máy chủ đang bận. Vui lòng thử lại sau."), bỏ qua `Retry-After`.
- **Sửa:** dùng `serviceBusyMessage` (`api/errors.ts`) ở các chỗ đó. Không đổi câu của các lỗi khác.
- **Test đỏ trước** (MSW trả 503 kèm `Retry-After: 3`), mỗi màn một ca: thấy "thử lại sau 3 giây"; chữ đang sửa còn nguyên; bấm lại thì gửi request mới.
- **Message:** `fix(frontend): edit screens show the Retry-After wait when the server is busy and keep the draft (FE-16, AD-018)`
- **Commit:** `279cef4`

### 3. [x] Cuộc họp còn transcript nhưng lần chạy lại gần nhất thất bại (FE-20, FE-19)
- Sau việc 3 của B hôm nay, một lần chạy lại hỏng sẽ để cuộc họp ở `ready` hoặc `partial`, còn job gần nhất `failed`. Giao diện chưa có test cho tổ hợp này.
- **Test (MSW):** cuộc họp `ready`, `latest_job` `failed` với `AUDIO_NOT_FOUND`:
  - transcript, tóm tắt và nút xuất biên bản vẫn dùng được;
  - thẻ tiến độ báo lần xử lý gần nhất thất bại kèm câu của mã lỗi;
  - danh sách cuộc họp không hiện cuộc họp đó là "Xử lý thất bại".
- Ca nào đỏ thì sửa trong cùng commit. Ca nào xanh sẵn thì ghi rõ trong file này và trong thân commit.
- **Message:** `test(frontend): a ready meeting whose latest rerun failed keeps its transcript, summary and export (FE-20, FE-19)`
- **Commit:** `55b2e2a`

### 4. [x] Upload nhận 422 `IDEMPOTENCY_KEY_REUSED` (FE-05, RT-10)
- Việc 1 và 2 của B hôm nay: cùng `Idempotency-Key` mà khác nội dung thì API trả **422 `IDEMPOTENCY_KEY_REUSED`**. `useIdempotencyKey` đã đổi key khi nội dung đổi, nên giao diện thường không gặp mã này.
- **Sửa (chỉ frontend, không chờ B):**
  - Thêm câu tiếng Việt cho `IDEMPOTENCY_KEY_REUSED` vào `frontend/src/api/errors.ts`. **Chỉ A sửa `errors.ts` hôm nay.**
  - Trang tạo cuộc họp nhận mã này thì cấp key mới và báo người dùng bấm gửi lại. Không tự gửi lại, không mất file đã chọn.
- **Test (MSW):** lần đầu 422 `IDEMPOTENCY_KEY_REUSED`, bấm lại thì request mang key khác và tạo được cuộc họp.
- **Message:** `fix(frontend): upload gets a fresh idempotency key when the API reports the key was reused for other content (FE-05, RT-10)`
- **Commit:** `15770ff`

### 5. [x] Tick, hash (G0)
- Ghi hash từng commit; hash của chính commit này ghi "commit này".
- Chạy `npm run lint`, `npm test`, `npm run build`. Ghi số test và số skipped.
- **Message:** `docs(tasks): record 2026-11-30 member A results (G0)`
- **Commit:** `commit này`

## Việc chung (không tính commit)

- [ ] Review PR ngày 11-30 của B trong 18 giờ kể từ lúc mở; đối chiếu `IDEMPOTENCY_KEY_REUSED` với việc 4. **Đang chờ PR:** kiểm GitHub lúc `2026-11-30T07:47:40.116803+00:00`, chưa có PR mở (0). Không tính review là đã hoàn thành; phần FE không bị chặn.

## Kết quả local — 30/11/2026

- Bước 0: fast-forward main `72051ff` sau khi #88 đã merge; không lấy code nhánh Tài trực tiếp, không conflict.
- Việc 1: spec mới trong summary_fail; POST summarize nhận 202 sau audio expiry, job mới failed theo scenario nhưng transcript vẫn nguyên sau reload. 1 passed, 0 skipped/retry/pageerror. Retention ready hồi quy 1 passed. Fixture nhận ready/partial có transcript, giữ guard DB/storage/token; lỗi đỏ trước sửa là guard fixture chỉ nhận ready.
- Việc 2: MSW Retry-After 3 giây, trước sửa 10 failed/6 passed. Sau sửa nhóm 6 file đạt 37 passed/0 skipped, kiểm giữ draft/version, gửi lại khi bấm và lỗi cũ. Dùng chung serviceBusyMessage, không đổi contract.
- Việc 3: 2 ca MSW đã xanh sẵn khi test chờ đúng dữ liệu; không sửa code sản phẩm. Transcript/summary/export và nhãn ready ở danh sách giữ được khi latest_job failed/AUDIO_NOT_FOUND. Các lỗi wait/encoding/option RTL ban đầu là lỗi test, đã sửa, không ghi thành lỗi sản phẩm.
- Việc 4: trước sửa 1 failed/3 passed vì mã mới hiện lỗi không xác định. Sau sửa nhóm upload/page/hook/error 31 passed/4 file, 0 skipped; 422 IDEMPOTENCY_KEY_REUSED cấp key mới, giữ đúng File và chỉ gửi lại khi người dùng bấm. Kiểm bằng MSW, không khẳng định API thật của B đã có mã mới trên main.
- Gate: npm run lint, npm run typecheck, npm run format:check, npm test, npm run test:coverage, npm run gen:api và npm run build đều đạt. npm test và coverage đều **385 passed/60 file, 0 failed, 0 skipped**. Lines **88.72%**, branches **83.85%**, giữ ngưỡng 84.53/79.11. Type API sinh lại không drift. Ruff fixture sạch.
- Docs FE-05/16/17/19/20 và README frontend cập nhật; không sửa README chung. [Gate và SHA nguồn](../../docs/evidence/final/frontend-gates-2026-11-30.json), log cùng tên; [các bước chuyển tiếp chưa đạt](../../docs/evidence/final/frontend-transitions-2026-11-30.log) ghi riêng, không tính vào test xanh.
- Appdata phát triển giữ nguyên tập thư mục 144 audio/155 artifacts; storage E2E/container QA đã dọn, cổng 14173/18000 không còn listen. Không sửa backend, không dùng audio thật, không chạy model thật.
- Chưa push/mở PR đợt này, CI đợt này chưa chạy. Chờ review chéo B khi có PR; không tự merge.
