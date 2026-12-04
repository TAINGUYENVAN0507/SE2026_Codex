## Mục đích

Task: BE-10, BE-16, VT-018, RE-018, AD-018, BE-19, G0 — Member B ngày 2026-12-04.

Khi worker tạo lại tóm tắt, bản sửa lưu giữa lúc worker đọc và ghi có thể bị ghi đè;
action item vừa nâng version từ 1 lên 2 cũng có thể bị xóa theo danh sách ID cũ. PR
khóa summary và dùng DELETE có điều kiện để giữ bản sửa; version cũ nhận 409 khi
worker đã thay nội dung.

## Thay đổi chính

| Phần | Nội dung |
|---|---|
| Persister | Khóa và nạp lại summary trước khi so nội dung; chỉ tăng version khi thay content; DELETE action item theo source=ai/version=1 ngay tại SQL |
| Test tranh chấp | Log đỏ trên PostgreSQL cho cả hai lỗi; test ép thứ tự commit, xác nhận 409/current.version, giữ bản sửa và audit |
| Deadline và mutant | Statement timeout độc lập của test; giới hạn future; runner 90 giây/lượt; bổ sung Q05/Q06, đạt 7/7 KILLED |
| Metrics và tải | Một timeout thật xuất hiện ở process scrape khác; 20 PATCH cùng meeting qua 4 process đều 200; đo latency, SQL lấy khóa và khoảng chờ quan sát được |
| Contract và tài liệu | Sinh OpenAPI/type cho mô tả 409; ADR 0004; runbook có thử từng bước, số đo thực và event summary_persisted sau commit |

## Cần người khác xem

@TAINGUYENVAN0507 review/merge theo quy tắc nhóm. @mactuongmvt xác nhận mô tả 409 ở
`contracts/openapi.json` và type sinh tương ứng. Chỉ đổi mô tả, không đổi cấu trúc
request/response hoặc endpoint. API giữ hành vi 409 VERSION_CONFLICT hiện có; khi worker
thay content, version hiện tại tăng nên client cần đối chiếu bản nháp trước khi lưu lại.

Người dùng đã duyệt phạm vi contract, type sinh, ADR và file phân công trong phiên làm
việc. Không sửa logic frontend, pipeline, evaluation, CI hoặc hạ tầng; không có migration
hay dependency mới. Các database kiểm thử được tạo riêng, không dùng dữ liệu hiện có.

## Test evidence

```text
Linux / PostgreSQL 16 / Python 3.12.16, uv sync --locked:
python -m pytest -q -p no:cacheprovider -> 653 passed, 0 skipped, 0 xfailed, 0 warning
Windows / PostgreSQL 16 / Python 3.12.13:
python -m pytest -q -p no:cacheprovider -> 650 passed, 3 skipped vì nền tảng, 0 xfailed, 0 warning
Ba test skip trên Windows đều đạt trong lượt Linux.
Test summary khóa quan sát bằng pg_stat_activity: Windows 3 passed, Linux 3 passed.
Ruff check/format, OpenAPI --check -> đạt.
npm run gen:api -> không drift; npm run typecheck -> đạt.
Ma trận #97: baseline 70 passed; 7/7 KILLED; 48.221–60.600 giây/mutant, không cần ngắt DB thủ công.
Tải 20 request / 4 process: 20 HTTP 200, 0 HTTP 409/503/500; 20 audit event.
Lượt có lấy mẫu: p50 480.462 ms, p95 579.630 ms; khoảng chờ quan sát lớn nhất 202.914 ms.
```

[Bằng chứng và cách chạy lại](README.md), [số đếm gate](gate.json),
[môi trường và digest nguồn](env.json), [file thay đổi](files-changed.txt).

## Chưa làm

- Phép đo tải chạy HTTP localhost qua bốn process trên Windows; chưa đo trong stack
  Compose thật. Khoảng chờ là cận dưới do lấy mẫu cách ít nhất 2 ms; thời gian toàn câu
  SQL lấy khóa gồm cả round-trip, không coi là thời gian chờ thuần.
- Chưa có PR ngày 12-04 của A đang mở để review chéo; giữ việc review này mở.
- Chờ CI, consumer xác nhận mô tả contract và nhóm trưởng review/merge.

## Checklist

- [x] Đã đọc `structure/` và `rules/`; thay đổi ngoài backend đúng phạm vi đã được duyệt
- [x] Đúng 10 commit theo format `<type>(<scope>): ... (<TaskID>)`, được người dùng duyệt
- [x] Lint, format và test xanh; có log đỏ và test cho hai lỗi tranh chấp
- [ ] Đổi contract: đã sinh lại file; không đổi schema; chờ consumer xác nhận trong PR
- [x] Không có secret, audio, transcript thật hay dữ liệu cá nhân trong diff/log
- [x] Đã cập nhật ADR, runbook và bằng chứng
