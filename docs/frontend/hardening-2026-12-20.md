# Bổ sung FE — 20/12/2026

Theo yêu cầu người phụ trách FE, triển khai 19 mục từ audit trên main 7bfb48e. Các probe đỏ ban đầu và 452 test baseline lưu ngoài repo tại SE-local/fe-audit-20261220. Không tự push/merge.

## 01. fix(frontend): preserve transcript edit versions across refreshes (FE-10)

Giữ version lúc mở editor để dữ liệu cache mới không âm thầm cho ghi đè. EditVersionSnapshot tái hiện cache đổi trong lúc sửa; probe A13-segment đỏ trước sửa.

Kiểm tra: src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 02. fix(frontend): preserve speaker rename versions across refreshes (FE-11)

Tên nháp giữ version nguồn lúc bắt đầu sửa. Cache tên/version đổi không tự cấp quyền ghi đè; 409 vẫn giữ chữ. EditVersionSnapshot kiểm cả transcript và tên, probe A13-speaker đỏ trước sửa.

Kiểm tra: src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 03. fix(frontend): keep the meeting version used to start renaming (FE-02)

Chụp version cho form đổi tên cuộc họp, không lấy version vừa cập nhật ở cache. MeetingTitleSnapshot kiểm request cũ sau refresh, probe A14 đỏ trước sửa.

Kiểm tra: src/features/meetings/MeetingTitleSnapshot.test.tsx, src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 04. fix(frontend): keep unsaved notes when switching detail tabs (FE-12, FE-13)

Giữ các panel đã mở trong bộ nhớ của trang, ẩn panel không chọn; không lưu nội dung vào Web Storage. NotesDraftTabs tái hiện mất nháp A01 và kiểm bản nháp cùng cảnh báo F5 sau quay lại.

Kiểm tra: src/features/meetings/NotesDraftTabs.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 05. fix(frontend): confirm before replacing an unsaved task draft (FE-13)

Khi chuyển sang sửa việc khác hoặc rời form thêm đang có nội dung, yêu cầu xác nhận trước khi thay nháp. TaskDraftSwitch kiểm chọn ở lại, probe A02 đỏ trước sửa.

Kiểm tra: src/features/meetings/TaskDraftSwitch.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 06. fix(frontend): lock task editors while a save is pending (FE-13)

Khóa trường nhập, Hủy và các thao tác chuyển/xóa khi request đang chờ. TaskPendingEditor kiểm không thể mở nháp B trong lúc A đang lưu; mở lại được sau khi hoàn tất. Probe A03 đã tái hiện phản hồi cũ xóa nháp mới.

Kiểm tra: src/features/meetings/TaskPendingEditor.test.tsx, src/features/meetings/TaskDraftSwitch.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 07. fix(frontend): protect summary drafts while saving (FE-12)

Khóa nội dung, thêm/xóa ý và Hủy trong lúc đang gửi bản sửa, ngăn chữ gõ sau bị response cũ bỏ mất. SummaryPendingEditor kiểm request chậm và mở lại sau thành công; probe A04 đỏ trước sửa.

Kiểm tra: src/features/meetings/SummaryPendingEditor.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 08. fix(frontend): warn before discarding transcript and speaker edits (FE-10, FE-11, FE-16)

Nháp text và tên người nói đã sửa có cảnh báo trước F5/rời tài liệu, dùng cơ chế chung hiện có. Không thêm Web Storage. TranscriptUnsaved kiểm cả hai editor; probe A05 đỏ trước sửa.

Kiểm tra: src/features/meetings/TranscriptUnsaved.test.tsx, src/features/meetings/EditVersionSnapshot.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 09. fix(frontend): refresh edit history after saved changes (FE-14)

Vô hiệu cache lịch sử khi công việc/tóm tắt lưu thành công và sau API sửa transcript/người nói thành công. Không tạo lịch sử giả khi lỗi. HistoryAfterEdit kiểm quay lại trong staleTime 30 giây, probe A07 đỏ trước sửa.

Kiểm tra: src/features/meetings/HistoryAfterEdit.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 10. fix(frontend): allow retrying a failed task list (FE-13, FE-16)

Thử lại GET công việc ngay trong panel mà không reload trang. TaskLoadRetry kiểm lỗi rồi thành công, không lộ message thô; probe A06 đỏ trước sửa.

Kiểm tra: src/features/meetings/TaskLoadRetry.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 11. fix(frontend): retain evidence seeks while audio metadata loads (FE-08, FE-18)

Giữ yêu cầu tua theo nguồn audio đến khi metadata sẵn sàng, giới hạn theo thời lượng thật; nguồn khác không nhận yêu cầu cũ. PlayerPendingSeek kiểm không bị trả về giây 0, probe A08 đỏ trước sửa.

Kiểm tra: src/features/meetings/PlayerPendingSeek.test.tsx, src/features/meetings/PlayerSync.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 12. fix(frontend): ignore playback promises after pause or teardown (FE-08)

Mỗi ý định phát có generation; pause/ended/error/unmount vô hiệu kết quả chậm, không bật lại biểu tượng đang phát. PlayerLatePlay dùng play pending rồi pause, probe A09 đỏ trước sửa.

Kiểm tra: src/features/meetings/PlayerLatePlay.test.tsx, src/features/meetings/PlayerSync.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 13. fix(frontend): clear playback errors after a successful retry (FE-08, FE-16)

Lần phát lại thành công xóa cảnh báo lỗi cũ; request cũ đã bị vô hiệu không được đổi thông báo. PlayerErrorRecovery kiểm lỗi tạm thời rồi phát được, probe A15 đỏ trước sửa.

Kiểm tra: src/features/meetings/PlayerErrorRecovery.test.tsx, src/features/meetings/PlayerLatePlay.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 14. fix(frontend): preserve audio provenance when switching input tabs (FE-05, FE-06)

Nguồn upload/recording đi theo file thực tế và idempotency payload, không theo tab đang xem. Test UploadProvenance gửi file rồi đổi tab ghi âm vẫn nhận source upload; probe A10 đỏ trước sửa.

Kiểm tra: src/features/meetings/UploadProvenance.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 15. fix(frontend): bound generated meeting titles to the API limit (FE-05)

Tên tự sinh từ file giới hạn 200 ký tự UTF-16 và không cắt đôi surrogate pair; tên người dùng đã nhập được giữ. UploadTitleLimit tái hiện filename dài vượt giới hạn (A11).

Kiểm tra: src/features/meetings/UploadTitleLimit.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 16. fix(frontend): warn before leaving an active upload (FE-05, FE-16)

Dùng guard chung khi ghi âm hoặc đang upload. Guard gỡ khi hủy, hoàn tất hoặc unmount. UploadUnload kiểm F5 trong upload và sau hủy; A12 đỏ, A16 là regression baseline xanh.

Kiểm tra: src/features/meetings/UploadUnload.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 17. fix(frontend): reject known audio durations above the configured limit (FE-05)

Khi metadata hoặc đồng hồ ghi âm xác nhận quá max_duration_sec, hiển thị lỗi và chặn submit cả handler lẫn nút. Metadata không hữu hạn tiếp tục giao server xác thực. UploadDurationLimit kiểm quá giới hạn, đúng biên và không đọc được metadata (A18).

Kiểm tra: src/features/meetings/UploadDurationLimit.test.tsx, src/features/audio/validation.test.ts; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.

## 18. fix(frontend): honor configured export formats and recovery states (FE-15)

Menu chỉ cho xuất định dạng server công bố; chờ config, lỗi có retry, tập rỗng/định dạng lạ không tự bật TXT/JSON/Markdown. ExportConfiguration kiểm A19 và pending/error/recovery/empty/unknown. Bộ test export cũ được cấp QueryClient/config fixture để giữ nguyên kiểm tra download.

Kiểm tra: src/features/export/ExportMenu.test.tsx, src/features/meetings/ExportConfiguration.test.tsx; lint đạt. Số liệu gate cuối và hash từng commit được ghi sau khi hoàn tất.
