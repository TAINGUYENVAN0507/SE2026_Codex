# Bằng chứng quyền riêng tư và chống ghi âm lén (No Secret Recording & Privacy)

- **Ngày kiểm chứng:** 2026-12-24 (`main` tại `d6ac797`).
- **Tài liệu chính sách liên quan:** [`docs/privacy/data-policy.md`](../privacy/data-policy.md), [`evaluation/datasets/consent_form.md`](../../evaluation/datasets/consent_form.md), [`docs/evidence/ad-018/README.md`](ad-018/README.md).

---

## 1. Bảo đảm không ghi âm bí mật (No Secret Recording)

Hệ thống áp đặt cơ chế đồng ý tường minh ở **cả hai lớp giao diện (Frontend) và API (Backend)**, không tự động bật micro hay ghi âm ngầm dưới bất kỳ hình thức nào:

| Lớp kiểm soát | Mã nguồn | Test kiểm chứng | Hành vi được chứng minh |
|---|---|---|---|
| Chặn mở micro khi chưa đồng ý (`PRIV-02`) | `frontend/src/features/audio/useRecorder.ts`, `frontend/src/pages/NewMeetingPage.tsx` | `frontend/src/features/audio/useRecorder.test.tsx` (`PRIV-02: never requests the microphone before consent`) | Khi `consent === false`, `useRecorder.start(false)` dừng ngay và báo lỗi, tuyệt đối không gọi `navigator.mediaDevices.getUserMedia`. |
| Chỉ tạo file cục bộ sau khi người dùng chủ động dừng (`PRIV-04`) | `frontend/src/features/audio/useRecorder.ts` | `useRecorder.test.tsx` (`PRIV-04`, `moves from stopped to uploading and done only on explicit actions`) | Trạng thái ghi âm hiển thị công khai trên UI kèm đồng hồ đếm; khi dừng, mọi audio track được đóng (`track.stop()`) và chỉ tải lên khi người dùng bấm nút xác nhận tải lên. |
| Hủy hoặc rời trang tắt micro ngay (`PRIV-05`, `PRIV-09`) | `frontend/src/features/audio/useRecorder.ts` | `useRecorder.test.tsx` (`PRIV-05`, `PRIV-09`, `cancels a pending permission request before recording starts`) | Khi người dùng bấm hủy, hủy lúc đang chờ cấp quyền hoặc rời khỏi trang (unmount), mọi `MediaStreamTrack` đều bị dừng ngay và không sinh file hay gửi request tải lên. |
| Backend bắt buộc `consent_confirmed=true` | `backend/app/api/v1/meetings.py`, `backend/app/services/meetings/upload.py` | `backend/tests/api/test_upload_meeting.py::test_upload_meeting_without_consent_422` | Mọi request `POST /api/v1/meetings` thiếu hoặc có `consent_confirmed=false` đều bị từ chối với HTTP `422` mã `CONSENT_REQUIRED`. |
| Phiếu đồng ý cho buổi thu mẫu | `evaluation/datasets/consent_form.md` | Quy trình thu mẫu SH-01 | Mẫu phiếu đồng ý ghi âm có mục rút lại đồng ý và quy định không commit audio lên repo công khai. |

---

## 2. Cô lập dữ liệu, không gửi audio ra ngoài, xóa dữ liệu và log sạch

- **Không gửi tệp âm thanh ra bên thứ ba:** VAD, ASR và Diarization chạy on-premise. Tóm tắt LLM chỉ gửi văn bản transcript đã gộp khi `LLM_PROVIDER != disabled` ([`docs/privacy/data-policy.md`](../privacy/data-policy.md) mục 6).
- **Xóa dữ liệu khỏi mọi nơi lưu (PRIV-13):** Xóa cuộc họp (`DELETE /api/v1/meetings/{id}`) và xóa tài khoản (`DELETE /api/v1/auth/me`) xóa sạch DB, `idempotency_keys`, audio, artifacts, lượt chia sẻ và tin nhắn; chi tiết bảng đối chiếu nằm tại [`docs/evidence/ad-018/README.md`](ad-018/README.md).
- **Log sạch không rò rỉ dữ liệu cá nhân (PRIV-10, PRIV-11):** Kiểm tra canary trên API, worker, pipeline, access log uvicorn (`--no-access-log`), lỗi 422/500 và tin nhắn/nhóm (`backend/tests/privacy/`).
- **Phân quyền chia sẻ và chat (PRIV-12, PRIV-18, PRIV-19):** Người xem không đọc được bản AI gốc, lịch sử sửa `/edits`, hoặc cuộc họp đã bị thu hồi; người ngoài nhóm/hội thoại nhận `404`.

---

## 3. Lệnh chạy lại và kết quả thật (2026-12-24)

### Frontend — Recorder & Consent (Vitest)

```bash
cd frontend
npm test -- --run src/features/audio/useRecorder.test.tsx src/pages/NewMeetingPage.test.tsx
```

```text
 ✓ src/features/audio/useRecorder.test.tsx (7 tests) 72ms
 ✓ src/pages/NewMeetingPage.test.tsx (12 tests) 2414ms

 Test Files  2 passed (2)
      Tests  19 passed (19)
```

### Backend — Consent 422 & Bộ kiểm thử quyền riêng tư (PostgreSQL 16)

Chạy trên Windows 11 với PostgreSQL 16 (`DATABASE_URL=postgresql+psycopg://postgres:***@127.0.0.1:5432/codex_b_20261223`, `CI=1`, `PIPELINE_RESIDENT=0`):

```bash
cd backend
uv run pytest -q tests/api/test_upload_meeting.py -k "consent"
uv run pytest -q tests/privacy/
```

```text
# tests/api/test_upload_meeting.py -k "consent"
1 passed, 21 deselected in 1.62s

# tests/privacy/
207 passed in 72.42s (0:01:12)
```

---

## 4. Giới hạn đã biết

- Kiểm thử trình duyệt thật về hộp thoại cấp quyền micro của hệ điều hành không thể tự động hóa đầy đủ trong headless CI; hành vi `getUserMedia` và `MediaRecorder` được kiểm qua unit test có mock chuẩn (`useRecorder.test.tsx`).
- Như đã nêu tại [`docs/privacy/data-policy.md`](../privacy/data-policy.md), nếu bật `INFERENCE_URL` sang GPU thuê ngoài (`docs/deploy/vast.md`), audio sẽ đi qua kết nối đó tới máy GPU do nhóm tự vận hành; mặc định cục bộ audio không rời máy.
