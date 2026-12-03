# Đo runbook và tái hiện hồi quy ngày 2026-12-02

- Base của mã nguồn hiện tại: `5326178`; bổ sung hai ca `test_runbook_rerun_steps_on_postgres` trong lần đo này.
- Môi trường: Windows, Python 3.12, PostgreSQL 18.6 trong Ubuntu WSL, pipeline fake. Database riêng chỉ chứa dữ liệu tổng hợp; không dùng database phát triển đang có dữ liệu. PostgreSQL 16 đã được kiểm tra riêng trên CI của `2c81000` (623 passed).
- Các bước runbook và thời gian nằm ở [BE-19](../BE-19.md), số đo gốc ở [timings.json](timings.json). API chạy qua FastAPI TestClient, database/worker/pipeline subprocess chạy thật trên máy; phép đo không bao gồm HTTP qua mạng hoặc container Compose.

## Hai lỗi trên code trước sửa

Tạo snapshot từ `5326178`, giữ test hồi quy hiện tại, thay đúng bốn file dưới đây bằng bản tại `48a5980` (main trước các commit B hôm nay):

- `backend/app/api/v1/jobs.py`
- `backend/app/api/v1/segments.py`
- `backend/app/api/v1/speakers.py`
- `backend/app/services/idempotency/service.py`

Đây là lần tái hiện sau khi fix đã được commit, không phải log được ghi trước các commit ban đầu. Bản sao nằm trong `reports/` bị ignore; không thay đổi lịch sử hoặc mã nguồn trên nhánh làm việc.

Chạy hai test trong snapshot với database kiểm thử đỏ riêng:

```powershell
python -m pytest tests/integration/test_rerun_in_progress_postgres.py::test_transcript_edit_and_rerun_are_serialized_by_the_meeting_lock tests/integration/test_idempotency_payload_postgres.py::test_concurrent_same_key_with_different_titles_returns_201_and_422 -q --tb=short --show-capture=no -p no:cacheprovider
```

Kết quả [red-tests.log](red-tests.log): **2 failed trong 2.97 giây**. Request chạy lại không đợi khóa cuộc họp; race upload trả `[201, 409]` thay vì `[201, 422]`.

## Mã nguồn hiện tại và bước runbook

Chạy tuần tự hai file integration hiện tại trên database kiểm thử xanh riêng, không chạy đồng thời test đỏ trên cùng database vì fixture tự migration/downgrade mỗi test:

```powershell
python -m pytest tests/integration/test_rerun_in_progress_postgres.py tests/integration/test_idempotency_payload_postgres.py -q -s -p no:cacheprovider
```

Kết quả [green-tests.log](green-tests.log): **15 passed trong 43.35 giây**, không skipped/xfail/warning. Log rút gọn chỉ giữ output số đo và tóm tắt pytest; không chứa nội dung transcript, thông tin đăng nhập, audio hoặc dữ liệu họp thật.

## Giới hạn và các lượt không dùng làm kết quả

- Các lượt ban đầu bị skip do WSL không được giữ hoạt động/đường kết nối localhost không ổn định. Lượt cuối dùng IP nội bộ WSL đã kiểm tra và giữ phiên WSL chạy trong thời gian đo.
- Một lượt xanh ban đầu bị lỗi `UndefinedTable` do chạy hai suite migration trên cùng database; đã chạy lại tuần tự, tách database đỏ và xanh. Không sử dụng lượt lỗi đó làm bằng chứng cho hành vi sản phẩm.
- Một lần đo mỗi kịch bản, không phải phân phối latency. Metric stage cộng dồn trong process; số đo worker phụ thuộc máy và pipeline fake.
