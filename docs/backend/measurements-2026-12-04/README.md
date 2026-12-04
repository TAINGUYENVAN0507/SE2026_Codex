# Bằng chứng Member B ngày 2026-12-04

Theo `plan.md` mục 6.2 (Role B) và phân công Đợt 23 sau hạn nộp, chỉ sửa lỗi, test và tài liệu.
Nền `e0fee97`, nhánh `haquang`; `git fetch origin` xác nhận `origin/main` cùng nền này.
Python 3.12.13, PostgreSQL 16.15 chạy trong container có sẵn, client/API trên Windows 11.
Không đổi endpoint, cấu trúc response hoặc migration. OpenAPI/type chỉ đổi mô tả 409.
Người dùng đã duyệt sửa đúng các file dùng chung của việc 7, 8, 10 trong phiên làm việc.

## Tái hiện và bản sửa

- [01-summary-red.log](01-summary-red.log): test của C chạy với `--runxfail` trước sửa,
  **1 failed**, bản sửa bị ghi đè dù version bằng 2.
- [02-action-item-red.log](02-action-item-red.log): hai kết nối ép bản sửa version 1 → 2
  commit giữa bước chọn và xóa của worker, **1 failed, 2 deselected**, hàng bị xóa.
- Worker nay khóa hàng summary, nạp lại trước khi so nội dung và tăng version khi thay
  `content`. Bản sửa cũ nhận 409 rồi có thể lưu lại sau khi đối chiếu bản mới. Nội dung
  không đổi hoặc đang được giữ cho người dùng thì không tăng version.
- Action item được xóa bằng điều kiện SQL `source='ai' AND version=1`, không xóa theo
  danh sách ID đã đọc. Test unit kiểm cả AI đã sửa và công việc do người dùng tạo.
- [05-multiprocess.log](05-multiprocess.log): **11 passed**, gồm một timeout PostgreSQL
  thật ở process request; ba interpreter scrape khác đều thấy counter bằng 1. Không cần
  đổi cách đăng ký metric. Gate cuối có thêm một test unit action item sau lượt này.
- [09-summary-runbook.log](09-summary-runbook.log): **16 passed**, gồm runbook, unit
  persister và contract. [runbook.json](runbook.json) chỉ chứa số đo và kết quả so sánh;
  canary xác nhận JSON log không chứa nội dung bản sửa. Sau rerun, summary ở version 2,
  bản sửa khớp một audit event; event worker ghi quyết định giữ bản sửa sau commit.

## Ma trận gỡ ngược #97

[02-reverse-97-after-b.json](02-reverse-97-after-b.json),
[log tổng](02-reverse-97-after-b.log), [baseline](reverse-baseline.log).
Đọc nguyên danh sách `docs/evidence/vt-018/mutation-2026-12-04/mutants-97.json` của C.
Baseline **70 passed**, không có fail hoặc skip. **7/7 KILLED**, không có TIMEOUT.

| Mutant | Kết quả | Thời gian toàn lượt (s) |
|---|---|---:|
| Q01 | KILLED | 49.505 |
| Q02 | KILLED | 60.600 |
| Q03 | KILLED | 56.694 |
| Q04 | KILLED | 51.348 |
| Q05 | KILLED | 48.221 |
| Q06 | KILLED | 49.462 |
| Q07 | KILLED | 51.272 |

Q02 fail bằng deadline độc lập của test, không cần `pg_terminate_backend`. Các test
PostgreSQL nhiều kết nối đặt `statement_timeout=3s`; `future.result(timeout=...)` một
mình không đủ vì thoát ThreadPoolExecutor vẫn đợi thread bị chặn. Script còn chặn cả
lượt ở 90 giây và không tính TIMEOUT thành KILLED. Phục hồi nguyên byte file sau mỗi
mutant, lưu digest của file đã phục hồi. Q05 bị bắt bằng ca mặc định expire_on_commit
đã hết hiệu lực vì object được đọc lại trước khi khóa; Q06 bị bắt bằng lỗi FileTooLargeError
sau khi file đã được ghi, kiểm dọn thư mục, nhả key và thử lại cùng key.

Ma trận giới hạn ở bảy chỗ sửa của #97 và bảy file test chọn trước; không phải mutation
score của toàn bộ backend. Ba future ở các test SQLite cũ được thêm hạn 35 giây sau
lượt ma trận; không đổi nội dung kiểm tra và đều được chạy lại trong gate toàn backend.

## Hai mươi bản sửa trên cùng cuộc họp

HTTP localhost thật qua **4 process Uvicorn**, `API_MAX_INFLIGHT=20`, pool 20/process,
PostgreSQL 16. Dùng một user tổng hợp, một meeting, 20 segment khác nhau; thả cùng barrier.
Không chạy worker AI vì kịch bản chỉ đo PATCH. Cả hai lượt có 20 audit event, mỗi segment
ở version 2 và quan sát đủ bốn process API sẵn sàng. Mọi process do harness tạo đã dừng.

| Số đo | Lượt đầu | Lượt bổ sung quan sát chờ khóa |
|---|---:|---:|
| HTTP 200 / 409 / 503 / 500 | 20 / 0 / 0 / 0 | 20 / 0 / 0 / 0 |
| p50 (ms), nearest-rank | 535.715 | 480.462 |
| p95 (ms), nearest-rank | 737.414 | 579.630 |
| SQL lấy khóa lâu nhất (ms) | 257.444 | 205.985 |
| Khoảng chờ khóa dài nhất quan sát được (ms) | Không lấy mẫu | 202.914 |
| Số mẫu trạng thái đang chờ khóa | Không lấy mẫu | 132 |

[Lượt đầu](contention-4-process/summary.json),
[lượt có lấy mẫu](contention-4-process-waits/summary.json),
[mẫu chờ khóa](contention-4-process-waits/lock-wait-samples.json).
Thời gian SQL gồm cả chờ khóa và round-trip. Khoảng chờ quan sát qua
`pg_stat_activity.wait_event_type='Lock'` là cận dưới vì lấy mẫu cách ít nhất 2 ms;
khóa mẫu theo `(pid, query_start)` để không gộp hai câu SQL khác nhau.
Hai lượt là kiểm chứng chức năng và đo tại máy này, không phải so sánh hiệu năng hay
benchmark trong container Compose. Không suy diễn thành ngưỡng SLO.

## Chạy lại

Dùng database PostgreSQL **kiểm thử riêng**. Fixture pytest chạy migration lên/xuống;
không trỏ tới database có dữ liệu cần giữ. Hai lượt tải dùng hai database mới, harness
từ chối database đã có bảng ứng dụng và không drop/truncate database.

Trong `backend/`, đặt `DATABASE_URL`, `DEBUG=false`, JWT kiểm thử ngẫu nhiên ít nhất 32
byte, `CI=1`, `REQUIRE_FFPROBE=1`, `PYTHONUTF8=1`, thư mục TEMP/TMP có quyền ghi; cài ffmpeg.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=<thu-muc-test-moi>
.venv/Scripts/python.exe scripts/reverse_mutants.py --spec ../docs/evidence/vt-018/mutation-2026-12-04/mutants-97.json --out ../docs/backend/measurements-2026-12-04/02-reverse-97-after-b.json
.venv/Scripts/python.exe -m scripts.measure_segment_contention --out <thu-muc-ket-qua-moi>
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m ruff format --check .
.venv/Scripts/python.exe -m scripts.generate_openapi --check
```

Log dùng UTF-8 qua `2>&1 | Out-File -Encoding utf8 <file>`. Các lượt trong phiên này dùng
launcher cục bộ không commit để chọn database kiểm thử, đặt JWT ngẫu nhiên và thư mục
tạm riêng; các lệnh ở trên chạy trực tiếp cùng module/script, không cần launcher đó.

## Gate cuối

- [Linux toàn backend](10-backend-linux-gate.log): **653 passed, 0 skipped, 0 xfailed,
  0 warning**, 335.24 giây. Python 3.12.16 trong image API có sẵn, source mount chỉ đọc;
  `uv sync --locked` cài đủ dev dependency trong môi trường tạm của container. Database
  thử nghiệm riêng trên PostgreSQL 16, nghe cả IPv4/IPv6. Container tự xóa sau lượt chạy.
- [Windows toàn backend](10-backend-gate.log): **650 passed, 3 skipped, 0 xfailed,
  0 warning**, 275.23 giây. Ba skip giữ nguyên: CPU affinity Linux, quyền symlink Windows,
  và `/proc`; cả ba đã chạy và đạt trong lượt Linux. Không bỏ marker hoặc giả lập nền tảng.
- Test summary dùng `pg_stat_activity` xác nhận request thật sự chờ khóa, thay cho sleep
  cố định. Kiểm tra bổ sung: [Windows 3 passed](01-summary-lock-observed.log),
  [Linux 3 passed](01-summary-lock-observed-linux.log), database riêng với gate toàn suite.
- Ruff check và format sạch trên cả Windows và Linux; [OpenAPI --check](10-linux-openapi.log)
  đạt. [gen:api không drift và typecheck frontend](07-frontend.log) đạt.
- [env.json](env.json) ghi phiên bản và digest mã nguồn;
  [gate.json](gate.json) ghi số đếm từ JUnit;
  [files-changed.txt](files-changed.txt) liệt kê chính xác file nguồn/contract/tài liệu
  thay đổi. Log/JUnit bỏ hostname và thay đường dẫn hồ sơ người dùng bằng placeholder;
  giữ nguyên kết quả kiểm thử. Không lưu URL kết nối hoặc JWT.

## Trạng thái Git và phạm vi

Người dùng đã duyệt [kế hoạch đúng 10 commit](commit-plan.md), push `haquang` và mở PR
vào `main`. Hash thật của từng commit ghi trong [file phân công](../../../tasks/2026-12-04/member-b.md);
commit cuối tự ghi "commit này". PR vào `main` do nhóm trưởng review và merge, chờ CI
và consumer xác nhận mô tả contract. Đã kiểm tra lại PR đang mở của A bằng GitHub
connector trước khi chốt; chưa thấy PR ngày 12-04 để review chéo. Giữ việc này mở khi A tạo PR.

Mã nguồn chỉ thuộc backend; ngoài backend là các file contract/type sinh, ADR và file
phân công đã được người dùng duyệt. Không đổi pipeline, evaluation, CI, hạ tầng hoặc
logic frontend. Không thêm dependency, secret, audio, transcript thật hoặc dữ liệu cá nhân.
