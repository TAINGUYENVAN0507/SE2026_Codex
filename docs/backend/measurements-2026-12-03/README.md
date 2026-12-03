# Số đo và kiểm chứng Member B ngày 2026-12-03

Phạm vi: các task BE-10, BE-16, RT-10, VT-018, RE-018, AD-018 của Member B. Dữ liệu tổng hợp; không dùng DB phát triển hoặc audio/transcript thật. Test tập trung, lặp và runbook qua FastAPI TestClient trên Windows; gate toàn bộ chạy thêm trong Linux container. DB PostgreSQL 16 trong container riêng, cổng loopback 55433 cho Windows; Linux QA dùng cùng network namespace với container DB. Không phải benchmark tải.

**Gate cuối Linux: 640 passed, 0 failed, 0 skipped, 0 xfailed, 0 warning trong 373,56 giây.** Coverage toàn backend 94%; `segments.py` và `speakers.py` 100%, upload 97%. [Log](10-full-backend.log), [số đếm và coverage](backend-summary.json). Nguồn repo mount chỉ đọc, coverage ghi vào volume kết quả riêng; dùng API image sẵn có và cài đúng dependency dev từ lockfile trong container QA, không sửa image hay service phát triển.

## Bằng chứng đỏ và xanh

- `01-keyed-red.log`: bỏ riêng bước khóa lại sau commit key; test của C (đã bỏ xfail) đỏ vì request sửa chen vào.
- `03-timeout-red.log`: bốn ca segment/speaker/rerun/keyed-rerun đỏ trước khi thêm giới hạn chờ; `statement_timeout=900ms` chỉ là chốt kết thúc test đỏ.
- `03-locks-green.log`: 15 ca integration đạt sau khi thêm timeout.
- `04-upload-red.log`: lỗi storage để lại thư mục; probe và commit đã xanh sẵn (1 fail, 2 pass). Bổ sung dọn thư mục cho lỗi lưu file.
- `05-targeted-green.log`: 57 ca tập trung đạt, trước khi thêm ca khóa lại hết hạn và bỏ người nói.
- `05-targeted-final.log`: **60 passed**, 0 skipped/xfailed/warning trong 53,01 giây trên nguồn cuối; `segments.py` và `speakers.py` đều 100% dòng. Hai nhánh kiểm text rỗng/quá dài và tên rỗng trong router được bỏ vì Pydantic đã strip và kiểm giới hạn trước router. Nhánh `text=null`, bỏ người nói và UPDATE không khớp có test riêng.
- `lock-repeat.json` và `repeat-01.log` tới `repeat-20.log`: số đếm và thời gian từng lượt, do script tạo trực tiếp.
- `09-runbook.log` và `runbook.json`: thời gian thật cho SQL tìm blocker, timeout, rollback/thử lại và đọc metrics.
- `10-full-backend.log`: kết quả cuối cả backend với JWT kiểm thử tổng hợp đủ dài và PostgreSQL 16 riêng.
- `10-full-backend-windows.log`: 636 passed, 4 skipped, 0 xfailed, 0 warning trong 267,46 giây. Bốn skip liên quan Linux/symlink/IPv6 nên chạy bổ sung trong Linux để đáp ứng gate 0 skip.
- `10-linux-before-admission-test.log`: 639 passed, 1 failed, 0 skipped/xfailed/warning trong 374,88 giây. Test admission có sẵn đòi tổng thời gian chờ thực từ 0,5 s; thực tế là 0,477 s do lịch chạy request. Đổi test sang Event và đồng hồ giả tại riêng module admission để đo chính xác 0,2/0,4 s, giữ nguyên code app. Nhóm admission sau sửa 9 passed trong 2,02 giây. Đây là thay đổi test bổ sung trong việc ổn định kiểm thử (commit 6), không che lượt đỏ.
- `admission-repeat.json` và `admission-repeat.log`: test metric admission sau sửa đạt **20/20 lượt**, không retry; không thay ngưỡng test để che lỗi.

20 lượt test hai kết nối: **180 passed, 0 failed, 0 skipped/xfailed**; tổng 181,119 giây, từng lượt từ 8,180 tới 10,119 giây. Không retry. Thay `sleep(0.2/0.3)` bằng chờ PostgreSQL xác nhận `wait_event_type='Lock'` và có `pg_blocking_pids`.

Runbook: giữ khóa 24,500 ms; SQL chẩn đoán 16,636 ms; request 503 sau 740,968 ms (giới hạn 700 ms); rollback và gửi lại thành công 40,051 ms; đọc metrics 50,944 ms. Tìm đúng một hàng bị chặn, counter tăng 1, thử lại nhận 200/version 2.

Các log đỏ chỉ có dữ liệu tổng hợp. Lượt chẩn đoán ban đầu dùng JWT môi trường dài 31 byte gây `InsecureKeyLengthWarning` đã được dừng, không tính vào kết quả đạt; log nằm trong `reports/` không commit. Lượt cuối dùng khóa tổng hợp đủ dài, không thay đổi cấu hình thật của máy.

## Chạy lại

Trong `backend/`, đặt `DATABASE_URL` tới **DB kiểm thử riêng mới tạo**, `DEBUG=false`, `JWT_SECRET` tổng hợp ít nhất 32 byte, `PYTHONUTF8=1`, `CI=1`, `REQUIRE_FFPROBE=1`; cài ffmpeg. Fixture migration có downgrade nên không được trỏ DB có dữ liệu cần giữ.

```powershell
uv run --no-sync pytest -q -p no:cacheprovider --cov=app --cov-report=term-missing
uv run --no-sync python scripts/repeat_lock_tests.py --count 20 --out ../docs/backend/measurements-2026-12-03/lock-repeat.json
uv run --no-sync pytest tests/integration/test_meeting_lock_runbook.py -q -s -p no:cacheprovider
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync python scripts/generate_openapi.py --check
```

Trên máy chạy lần này dùng trực tiếp `.venv/Scripts/python.exe -m pytest` thay `uv run`: dependency đã có, còn uv mặc định thử build lại trong sandbox không truy cập được PyPI. Không đổi lockfile hoặc thêm dependency.

Ma trận gỡ ngược 7 bản sửa dùng script của C; xem [bằng chứng mutation](../../evidence/vt-018/mutation-2026-12-03/README.md). [Kế hoạch commit](commit-plan.md) ghi ranh giới từng commit.

Nguồn đo được chụp hash trong `source-manifest.json`. Bằng chứng được tạo từ working tree trước khi chia các commit; thông tin `head` trong phép đo là commit nền, không phải tuyên bố các file đo đã nằm trong commit nền đó. Đối chiếu hash file nguồn với bản cuối để xác nhận.
