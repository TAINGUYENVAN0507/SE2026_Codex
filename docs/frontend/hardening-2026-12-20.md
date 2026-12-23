# Bổ sung FE — 20/12/2026

Theo yêu cầu người phụ trách FE, triển khai 19 mục từ audit trên main 7bfb48e. Các probe đỏ ban đầu và 452 test baseline lưu ngoài repo tại SE-local/fe-audit-20261220. Không tự push/merge.

## 01. fix(frontend): preserve transcript edit versions across refreshes (FE-10)

Giữ version lúc mở editor để dữ liệu cache mới không âm thầm cho ghi đè. EditVersionSnapshot tái hiện cache đổi trong lúc sửa; probe A13-segment đỏ trước sửa.

Kiểm tra: src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 02. fix(frontend): preserve speaker rename versions across refreshes (FE-11)

Tên nháp giữ version nguồn lúc bắt đầu sửa. Cache tên/version đổi không tự cấp quyền ghi đè; 409 vẫn giữ chữ. EditVersionSnapshot kiểm cả transcript và tên, probe A13-speaker đỏ trước sửa.

Kiểm tra: src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 03. fix(frontend): keep the meeting version used to start renaming (FE-02)

Chụp version cho form đổi tên cuộc họp, không lấy version vừa cập nhật ở cache. MeetingTitleSnapshot kiểm request cũ sau refresh, probe A14 đỏ trước sửa.

Kiểm tra: src/features/meetings/MeetingTitleSnapshot.test.tsx, src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 04. fix(frontend): keep unsaved notes when switching detail tabs (FE-12, FE-13)

Giữ các panel đã mở trong bộ nhớ của trang, ẩn panel không chọn; không lưu nội dung vào Web Storage. NotesDraftTabs tái hiện mất nháp A01 và kiểm bản nháp cùng cảnh báo F5 sau quay lại.

Kiểm tra: src/features/meetings/NotesDraftTabs.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 05. fix(frontend): confirm before replacing an unsaved task draft (FE-13)

Khi chuyển sang sửa việc khác hoặc rời form thêm đang có nội dung, yêu cầu xác nhận trước khi thay nháp. TaskDraftSwitch kiểm chọn ở lại, probe A02 đỏ trước sửa.

Kiểm tra: src/features/meetings/TaskDraftSwitch.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 06. fix(frontend): lock task editors while a save is pending (FE-13)

Khóa trường nhập, Hủy và các thao tác chuyển/xóa khi request đang chờ. TaskPendingEditor kiểm không thể mở nháp B trong lúc A đang lưu; mở lại được sau khi hoàn tất. Probe A03 đã tái hiện phản hồi cũ xóa nháp mới.

Kiểm tra: src/features/meetings/TaskPendingEditor.test.tsx, src/features/meetings/TaskDraftSwitch.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 07. fix(frontend): protect summary drafts while saving (FE-12)

Khóa nội dung, thêm/xóa ý và Hủy trong lúc đang gửi bản sửa, ngăn chữ gõ sau bị response cũ bỏ mất. SummaryPendingEditor kiểm request chậm và mở lại sau thành công; probe A04 đỏ trước sửa.

Kiểm tra: src/features/meetings/SummaryPendingEditor.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 08. fix(frontend): warn before discarding transcript and speaker edits (FE-10, FE-11, FE-16)

Nháp text và tên người nói đã sửa có cảnh báo trước F5/rời tài liệu, dùng cơ chế chung hiện có. Không thêm Web Storage. TranscriptUnsaved kiểm cả hai editor; probe A05 đỏ trước sửa.

Kiểm tra: src/features/meetings/TranscriptUnsaved.test.tsx, src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 09. fix(frontend): refresh edit history after saved changes (FE-14)

Vô hiệu cache lịch sử khi công việc/tóm tắt lưu thành công và sau API sửa transcript/người nói thành công. Không tạo lịch sử giả khi lỗi. HistoryAfterEdit kiểm quay lại trong staleTime 30 giây, probe A07 đỏ trước sửa.

Kiểm tra: src/features/meetings/HistoryAfterEdit.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 10. fix(frontend): allow retrying a failed task list (FE-13, FE-16)

Thử lại GET công việc ngay trong panel mà không reload trang. TaskLoadRetry kiểm lỗi rồi thành công, không lộ message thô; probe A06 đỏ trước sửa.

Kiểm tra: src/features/meetings/TaskLoadRetry.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 11. fix(frontend): retain evidence seeks while audio metadata loads (FE-08, FE-18)

Giữ yêu cầu tua theo nguồn audio đến khi metadata sẵn sàng, giới hạn theo thời lượng thật; nguồn khác không nhận yêu cầu cũ. PlayerPendingSeek kiểm không bị trả về giây 0, probe A08 đỏ trước sửa.

Kiểm tra: src/features/meetings/PlayerPendingSeek.test.tsx, src/features/meetings/PlayerSync.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 12. fix(frontend): ignore playback promises after pause or teardown (FE-08)

Mỗi ý định phát có generation; pause/ended/error/unmount vô hiệu kết quả chậm, không bật lại biểu tượng đang phát. PlayerLatePlay dùng play pending rồi pause, probe A09 đỏ trước sửa.

Kiểm tra: src/features/meetings/PlayerLatePlay.test.tsx, src/features/meetings/PlayerSync.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 13. fix(frontend): clear playback errors after a successful retry (FE-08, FE-16)

Lần phát lại thành công xóa cảnh báo lỗi cũ; request cũ đã bị vô hiệu không được đổi thông báo. PlayerErrorRecovery kiểm lỗi tạm thời rồi phát được, probe A15 đỏ trước sửa.

Kiểm tra: src/features/meetings/PlayerErrorRecovery.test.tsx, src/features/meetings/PlayerLatePlay.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 14. fix(frontend): preserve audio provenance when switching input tabs (FE-05, FE-06)

Nguồn upload/recording đi theo file thực tế và idempotency payload, không theo tab đang xem. Test UploadProvenance gửi file rồi đổi tab ghi âm vẫn nhận source upload; probe A10 đỏ trước sửa.

Kiểm tra: src/features/meetings/UploadProvenance.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 15. fix(frontend): bound generated meeting titles to the API limit (FE-05)

Tên tự sinh từ file giới hạn 200 ký tự UTF-16 và không cắt đôi surrogate pair; tên người dùng đã nhập được giữ. UploadTitleLimit tái hiện filename dài vượt giới hạn (A11).

Kiểm tra: src/features/meetings/UploadTitleLimit.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 16. fix(frontend): warn before leaving an active upload (FE-05, FE-16)

Dùng guard chung khi ghi âm hoặc đang upload. Guard gỡ khi hủy, hoàn tất hoặc unmount. UploadUnload kiểm F5 trong upload và sau hủy; A12 đỏ, A16 là regression baseline xanh.

Kiểm tra: src/features/meetings/UploadUnload.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 17. fix(frontend): reject known audio durations above the configured limit (FE-05)

Khi metadata hoặc đồng hồ ghi âm xác nhận quá max_duration_sec, hiển thị lỗi và chặn submit cả handler lẫn nút. Metadata không hữu hạn tiếp tục giao server xác thực. UploadDurationLimit kiểm quá giới hạn, đúng biên và không đọc được metadata (A18).

Kiểm tra: src/features/meetings/UploadDurationLimit.test.tsx, src/features/audio/validation.test.ts; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 18. fix(frontend): honor configured export formats and recovery states (FE-15)

Menu chỉ cho xuất định dạng server công bố; chờ config, lỗi có retry, tập rỗng/định dạng lạ không tự bật TXT/JSON/Markdown. ExportConfiguration kiểm A19 và pending/error/recovery/empty/unknown. Bộ test export cũ được cấp QueryClient/config fixture để giữ nguyên kiểm tra download.

Kiểm tra: src/features/export/ExportMenu.test.tsx, src/features/meetings/ExportConfiguration.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## 19. fix(frontend): standardize Vietnam time and finalize edge-case regressions (FE-02, FE-08, FE-20)

Mọi thời điểm dùng Asia/Ho_Chi_Minh theo contract, ngày fallback đúng qua nửa đêm và giữ ngày nhập. MeetingTimezone kiểm trên TZ=UTC. Chốt test strict và regression player đổi nguồn; toàn bộ gate và giới hạn ghi trong docs/frontend/hardening-2026-12-20.md.

Kiểm tra: src/features/meetings/MeetingTimezone.test.ts, src/features/jobs/JobTimes.test.tsx, src/features/audio/RemoteAudioPlayer.test.tsx, src/features/meetings/PlayerLatePlay.test.tsx, src/features/meetings/PlayerPendingSeek.test.tsx; lint đạt. Kết quả gate toàn bộ và danh sách commit ở cuối tài liệu.

## Kiểm tra toàn bộ và phạm vi

- Baseline `7bfb48e`: 452 test / 75 file. Sau bổ sung: **483 test / 93 file**, 0 failed/skipped (tăng 31 test).
- Coverage lines **91.01%**, branches **86.72%**; giữ ngưỡng 88/84 và include/exclude.
- TypeScript, lint, format, production build, sinh API và kiểm không drift đều đạt.
- Chạy riêng `TZ=UTC`: 14 test / 3 file đạt, gồm ngày gần nửa đêm và giữ ngày họp đã nhập.
- 14 E2E chọn: API thật, PostgreSQL riêng, worker/pipeline fake, audio sinh tổng hợp; 0 retry/failed/flaky/skipped.
- Axe list/upload/detail/settings ở 1280 và 360px: 0 serious/critical, không tràn ngang. Đã xem ảnh detail desktop/mobile; giữ bố cục hiện hành. Impeccable detector trả `[]` cho các UI đã sửa.
- Database/container/storage E2E đã dọn; audio/artifacts phát triển không thay đổi.

[Số liệu và lệnh kiểm tra](../evidence/final/frontend-hardening-2026-12-20.json).
Log, probe baseline và ảnh nằm ngoài Git trong `D:/Project/CNPM/SE-local/fe-hardening-20261220` và `fe-audit-20261220`.
Bộ test strict cuối đã bỏ tham số `exact` không thuộc API `getByRole` của Testing Library; so khớp chuỗi tên đã chính xác mặc định. Bổ sung kiểm player kết thúc/lỗi/đổi nguồn khi `play()` pending và clamp tua theo metadata.

Nháp được giữ qua đổi tab trong nội dung cuộc họp, chỉ ở bộ nhớ; không lưu lâu dài và không chặn mọi điều hướng SPA. `beforeunload` dành cho đóng/tải lại tài liệu. Thời lượng không đọc được vẫn giao máy chủ kiểm; config export rỗng/lạ không tự cho phép định dạng.

Chưa đánh giá AI thật/GPU, điện thoại vật lý hoặc screen reader; pipeline fake không chứng minh chất lượng ASR/tóm tắt. Năm ứng viên ngoài phạm vi audit chưa triển khai. Không tạo task ngày giả hoặc sửa phân công cũ; đây là đợt bổ sung theo yêu cầu trực tiếp của người phụ trách FE. Mọi commit ở local `vantuong`, chưa push/mở PR/merge.

## Các commit local

- 01: `05a50db` — fix(frontend): preserve transcript edit versions across refreshes (FE-10)
- 02: `53f94df` — fix(frontend): preserve speaker rename versions across refreshes (FE-11)
- 03: `da7feda` — fix(frontend): keep the meeting version used to start renaming (FE-02)
- 04: `970d590` — fix(frontend): keep unsaved notes when switching detail tabs (FE-12, FE-13)
- 05: `8f48ffe` — fix(frontend): confirm before replacing an unsaved task draft (FE-13)
- 06: `4f39484` — fix(frontend): lock task editors while a save is pending (FE-13)
- 07: `4afb045` — fix(frontend): protect summary drafts while saving (FE-12)
- 08: `385c1d7` — fix(frontend): warn before discarding transcript and speaker edits (FE-10, FE-11, FE-16)
- 09: `254b194` — fix(frontend): refresh edit history after saved changes (FE-14)
- 10: `cb4ed68` — fix(frontend): allow retrying a failed task list (FE-13, FE-16)
- 11: `ca523b7` — fix(frontend): retain evidence seeks while audio metadata loads (FE-08, FE-18)
- 12: `fa5ae34` — fix(frontend): ignore playback promises after pause or teardown (FE-08)
- 13: `a29a813` — fix(frontend): clear playback errors after a successful retry (FE-08, FE-16)
- 14: `6d042d8` — fix(frontend): preserve audio provenance when switching input tabs (FE-05, FE-06)
- 15: `96ff37c` — fix(frontend): bound generated meeting titles to the API limit (FE-05)
- 16: `9614b27` — fix(frontend): warn before leaving an active upload (FE-05, FE-16)
- 17: `1b4218b` — fix(frontend): reject known audio durations above the configured limit (FE-05)
- 18: `b4e4dd4` — fix(frontend): honor configured export formats and recovery states (FE-15)
- 19: commit chứa phần múi giờ và kết quả tích hợp cuối; tra bằng `git log 7bfb48e..vantuong --oneline --reverse`.


## Cập nhật tích hợp — 23/12/2026

PR #123 được đồng bộ với main `4d53d17`, kết hợp bản sửa duration WebM mới với pending seek/playback của 19 commit FE. Thêm 5 test tích hợp; gate local mới đạt **491 test / 94 file**, coverage dòng **91,20%**, nhánh **86,81%**. Các câu “chưa push/mở PR” phía trên mô tả thời điểm hoàn tất đợt 20/12, không phải trạng thái hiện tại của PR. Chi tiết và giới hạn kiểm tra lần tích hợp này nằm ở [báo cáo đồng bộ PR #123](pr123-sync-2026-12-23.md).
