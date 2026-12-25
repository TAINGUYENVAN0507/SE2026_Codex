# ADR 0004: Trạng thái cuộc họp trong lúc chạy lại

- **Trạng thái:** Đề xuất (2026-12-02). Chờ nhóm trưởng review.
- **Người đề xuất:** B.
- **Task:** AD-018, BE-10, BE-16.

## Bối cảnh

Ở Đợt 19, lỗi trước #90 làm cuộc họp `ready`/`partial` chuyển sang `failed` ngay khi nhận job chạy lại. Nếu job lỗi trước khi ghi transcript mới, transcript cũ vẫn còn trong cơ sở dữ liệu nhưng UI ẩn kết quả. Hai điểm chặn trong review #90 liên quan tới việc khóa các chỉnh sửa đang chạy lại và dấu nội dung của upload. Ngày 2026-12-02, kiểm thử hồi quy bổ sung phát hiện job chạy lại toàn bộ cuộc họp `partial` vẫn làm `GET /summary` báo `failed` trong khi job đang chờ.

## Quyết định

- Cuộc họp đã có kết quả giữ `ready` hoặc `partial` khi nhận job chạy lại. Worker chỉ cập nhật trạng thái cuối khi job kết thúc; lỗi trước khi ghi transcript mới không làm mất trạng thái và transcript cũ.
- Summary trả `pending` khi cuộc họp có bất kỳ job `queued`, `running` hoặc `retry_scheduled` nào. Job từ đầu pipeline hay từ `summarize` đều kết thúc bằng bước summary.
- Thao tác sửa segment hoặc speaker và thao tác nhận job chạy lại khóa cùng hàng meeting bằng `SELECT ... FOR UPDATE`. Chỉ một phía được đi qua kiểm tra và commit tại một thời điểm. Nếu sửa transcript được commit trước, job chạy lại từ pipeline trả `HAS_USER_EDITS`; nếu job ghi transcript được nhận trước, chỉnh sửa trả `JOB_ALREADY_ACTIVE`.
- Thay đổi được bao phủ bởi [test trạng thái summary khi chạy lại](../../backend/tests/integration/test_rerun_in_progress_postgres.py), [test khóa giữa sửa và chạy lại](../../backend/tests/integration/test_rerun_in_progress_postgres.py), và các test kiểm tra lỗi của [test mã lỗi](../../backend/tests/contract/test_error_codes.py).

## Phương án đã cân nhắc

| Phương án | Hệ quả |
|---|---|
| Chuyển mọi meeting sang `processing` khi nhận job | Ẩn kết quả cũ khi retry thất bại sớm; buộc UI xử lý thêm trạng thái trung gian và không phản ánh dữ liệu còn đọc được. |
| Chỉ báo summary `pending` cho job có `from_stage=summarize` | Job chạy lại toàn bộ hoặc từ ASR vẫn có thể tạo summary, nhưng UI hiển thị `failed` và cho bấm một thao tác đang bị 409 từ chối. |
| Chỉ kiểm tra trạng thái job mà không khóa meeting | Request sửa và request chạy lại có thể cùng qua kiểm tra; worker có thể ghi đè chỉnh sửa vừa commit. |

## Bổ sung ngày 2026-12-03: thứ tự và thời gian giữ khóa

Ba đường sửa đoạn thoại, đổi tên người nói và tạo job đều khóa hàng `meetings` trước khi đọc job, kiểm tra bản sửa và cập nhật entity con. Khóa cùng hàng giúp các thao tác trong một cuộc họp tuần tự hóa; các cuộc họp khác vẫn xử lý độc lập. Giữ khóa tới commit bản sửa kèm audit hoặc commit job mới.

`check_or_start` cần commit bản ghi idempotency để request khác nhận biết key đang xử lý. Commit này cũng nhả khóa cuộc họp. Vì vậy `POST /jobs` phải khóa lại và nạp lại trạng thái meeting ngay sau commit đó, rồi mới kiểm tra `HAS_USER_EDITS`, audio và tạo job. Không được dùng kết quả kiểm tra trước commit để quyết định sau commit. Nếu transaction khác đã sửa trong khoảng giữa hai lần khóa, lần kiểm tra sau thấy bản sửa; nếu job đã khóa trước, request sửa chờ rồi nhận `JOB_ALREADY_ACTIVE`. Nếu khóa lại hết hạn, rollback transaction lỗi và giải phóng key đã commit để gửi lại được.

Giới hạn khởi tạo `DB_LOCK_TIMEOUT_MS=5000` dùng `set_config('lock_timeout', ..., true)`, tương đương `SET LOCAL`: chỉ có hiệu lực trong transaction PostgreSQL hiện tại và được đặt lại sau commit idempotency. PostgreSQL trả SQLSTATE `55P03` thì rollback, trả 503 `SERVICE_UNAVAILABLE` kèm `Retry-After: 2`. Lỗi DB khác giữ nguyên luồng xử lý lỗi. SQLite bỏ qua thiết lập này. Đây là giới hạn khởi tạo, chưa phải kết quả tối ưu dưới tải.

Các test trong [test khóa PostgreSQL](../../backend/tests/integration/test_rerun_in_progress_postgres.py):

- `test_a_keyed_rerun_keeps_the_meeting_lock_until_its_job_is_committed`: job có key đi trước, bản sửa đợi rồi bị 409.
- `test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock`: sửa segment hoặc speaker đi trước, job đợi rồi bị `HAS_USER_EDITS`.
- `test_busy_meeting_lock_returns_503_with_a_bounded_wait`: bốn đường request hết hạn hữu hạn, không thay đổi dữ liệu.
- `test_key_is_released_if_relocking_after_idempotency_commit_times_out`: giải phóng key khi lần khóa lại hết hạn, gửi lại nhận 202.

Phương án không chọn: khóa ở mức bảng làm các cuộc họp độc lập chặn nhau; advisory lock đòi hỏi mọi writer tuân thủ cùng quy ước khóa và cách ánh xạ ID, trong khi hàng meeting đã là tài nguyên chung. Giữ cả việc đăng ký key trong transaction tạo job tránh lần khóa lại nhưng đổi cách công bố trạng thái key đang xử lý; bản sửa này giữ hành vi idempotency hiện có và khóa lại trước mọi kiểm tra quyết định.

## Bổ sung ngày 2026-12-04: giữ bản sửa tóm tắt và công việc

`persist_summary` khóa hàng `summaries` bằng `SELECT ... FOR UPDATE` và nạp lại object
trước khi so `content` với `ai_content`. Khóa giữ đến commit kết quả summary và action item
trong cùng transaction. Nếu request sửa commit trước thì worker đọc bản mới và giữ nguyên
`content`; nếu worker khóa trước và thay nội dung chưa sửa thì tăng `version`, request sửa
theo version cũ nhận 409 `VERSION_CONFLICT` cùng `details.current.version`. Người dùng đọc
bản AI mới, đối chiếu bản nháp rồi gửi lại. Không tự áp bản nháp cũ lên nội dung mới.

Khi nội dung không đổi, hoặc worker giữ nội dung do người dùng sửa, không tăng version.
`ai_content` tiếp tục phản ánh kết quả tạo lại theo hành vi hiện có; các bản gốc từng job
trong `ai_outputs.payload` vẫn bất biến. Chỉ đổi trạng thái/model hoặc metadata không làm
tăng version của nội dung. Event `summary_persisted` ghi metadata quyết định sau commit;
worker không tạo `edit_events` giả cho thao tác của người dùng.

Action item AI cũ chỉ bị xóa bằng `DELETE ... WHERE meeting_id = ... AND source = 'ai'
AND version = 1`. PostgreSQL kiểm lại điều kiện nếu phải đợi transaction sửa, nên hàng
đã được người dùng nâng lên version 2 không bị xóa theo danh sách ID đọc trước đó. Công
việc người dùng tạo và công việc AI đã sửa được giữ; công việc AI chưa sửa có thể được
thay bằng ID mới. Worker không tăng version của một action item được giữ nguyên.

Phương án không chọn: chặn mọi sửa summary khi có job tóm tắt đang chạy. Summary cũ vẫn
có ích để chỉnh sửa trong lúc chờ LLM; khóa đúng hàng và kiểm version giải quyết tranh
chấp ở thời điểm commit mà không khóa thao tác trong toàn bộ thời gian job. Cũng không
chọn đọc version rồi xóa action item chỉ theo ID vì snapshot đó có thể đã cũ lúc DELETE.

Kiểm chứng: [test tranh chấp hai kết nối](../../backend/tests/integration/test_summary_edit_during_persist_postgres.py)
ép thứ tự worker trước và bản sửa trước; [test version](../../backend/tests/unit/test_persist_summary.py)
phủ nội dung đổi/không đổi/disabled/đã sửa; [test runbook](../../backend/tests/integration/test_summary_persist_runbook.py)
đối chiếu nội dung, phiên bản, JSON event và audit. Log đỏ/xanh ở
[bằng chứng ngày 12-04](../backend/measurements-2026-12-04/README.md).

## Bổ sung ngày 2026-12-07 về giới hạn chờ khóa của worker

Một phiên PostgreSQL giữ khóa hàng tóm tắt hoặc công việc có thể chặn worker
ngay sau khi pipeline đã tạo artifact. Worker dùng `DB_LOCK_TIMEOUT_MS`
(mặc định 5000 ms) cho mỗi lần chờ khóa trong transaction ghi tóm tắt. Với
SQLSTATE `55P03`, worker rollback kết quả ghi dở và dùng lịch backoff của job.
Lượt tiếp theo đọc lại checkpoint của cùng job rồi gọi persist. Nếu đã hết lượt,
worker lưu lỗi của stage `summarize`. Các lỗi SQL khác tiếp tục theo luồng lỗi sẵn có.

Thứ tự khóa các hàng người dùng có thể sửa là `summaries` trước, sau đó đến
`action_items` ở câu DELETE có điều kiện. `PUT /summary` chỉ cập nhật hàng
tóm tắt, còn `PATCH /action-items/{id}` chỉ cập nhật công việc của mình.
Cả hai ghi audit trong cùng transaction. Khi PostgreSQL kiểm khóa ngoại trên
hàng cuộc họp, hai transaction dùng chế độ khóa tương thích.
Không request nào giữ một hàng công việc rồi chờ hàng tóm
tắt, nên các đường ghi này không tạo ra vòng chờ ngược. PostgreSQL vẫn kiểm
lại `version = 1` nếu DELETE phải đợi bản sửa công việc commit.

`GET /api/v1/jobs/{job_id}` dùng `error.code=SUMMARY_LOCK_TIMEOUT` trên trường
`error.code` vốn có kiểu chuỗi. `status`, `error.stage` và `next_run_at`
đã đủ để client theo dõi lượt thử lại. Cập nhật mô tả OpenAPI, giữ nguyên các
trường và kiểu dữ liệu của `JobOut`.

[Test hết hạn và thử lại](../../backend/tests/integration/test_worker_summary_lock_timeout_postgres.py)
giữ khóa trên cả hai loại hàng và kiểm rollback, checkpoint.
[Test 20 lượt sửa song song](../../backend/tests/integration/test_summary_and_task_edit_burst_postgres.py)
đối chiếu từng lần lưu thành công với audit và trạng thái cuối.

## Hệ quả sau bổ sung

- UI có thể tiếp tục hiển thị kết quả đã có trong lúc chạy lại, đồng thời biết summary đang chờ.
- Khóa hàng meeting tuần tự hóa các thao tác sửa transcript/người nói với việc nhận job chạy lại; request đến sau có thể phải đợi transaction trước.
- Job từ pipeline không thể bắt đầu nếu đã có chỉnh sửa transcript do người dùng, trừ job chỉ tạo lại summary.

## Bổ sung ngày 2026-12-25: lần chạy đầu

Cuộc họp chưa có kết quả chuyển từ `queued` sang `processing` khi worker bắt đầu chạy job, và
giữ `processing` trong lúc chờ lần thử lại. Trước đó worker chỉ ghi trạng thái cuối, nên cuộc họp
đang chạy vẫn là `queued`: danh sách ghi "Chờ xử lý", bộ lọc "Đang xử lý" không thấy nó, và
transcript đã ghi xong vẫn bị giấu tới khi tóm tắt xong. Quy định cho cuộc họp đã có kết quả ở
trên không đổi. Test: `test_meeting_without_results_is_processing_while_its_job_runs` và
`test_job_and_meeting_terminal_states_are_committed_together`.
