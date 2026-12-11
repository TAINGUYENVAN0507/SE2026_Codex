# 2026-12-11 · Member B · API đọc và audio

- **Nhánh** `haquang` · **Mốc đầu ngày** `1dd9a60` sau khi cập nhật `origin/main`.
- **Kế hoạch** 15 commit, mục 044–058 của lịch 100 commit backend.
- **Lũy kế** 58/100 commit tính từ 08/12. Ba ngày trước đã có 43 commit.

| STT | Xong | Task ID | Việc | Commit |
|---:|:---:|---|---|---|
| 044 | [x] | BE-05, BE-14 | Đồng bộ trạng thái audio khi hết hạn lưu trữ | `617dafc` |
| 045 | [x] | BE-05, BE-10 | Đọc trạng thái summary đã lưu trên list và detail | `0dba74e` |
| 046 | [x] | BE-05, BE-07 | Đọc trạng thái fallback ngay khi có bản merge | `3e04dea` |
| 047 | [x] | BE-05, BE-07 | Giải mã cờ của đoạn thoại ở các định dạng đã lưu | `1f60e58` |
| 048 | [x] | BE-05 | Giữ cùng thứ tự và màu người nói trên các API | `cd18770` |
| 049 | [x] | BE-05 | Dùng cùng MIME cho metadata và phát audio | `3cdbac4` |
| 050 | [x] | BE-05 | Trả Content-Range hợp lệ cho tệp rỗng | `8930632` |
| 051 | [x] | BE-05, BE-14 | Xử lý tệp mất trước khi phát và đóng tệp khi client ngắt | `643ba27` |
| 052 | [x] | BE-05 | Giới hạn truy vấn job mới nhất ngay tại DB | `577f9a1` |
| 053 | [x] | BE-05, BE-12 | Kiểm ngân sách truy vấn với 1 và 100 cuộc họp | `42ba763` |
| 054 | [x] | BE-05 | Đối chiếu trạng thái artifact trên hai trang | `7a7e592` |
| 055 | [x] | BE-05, BE-07 | Kiểm API đọc bản merge cũ thiếu trường tùy chọn | `5ae1880` |
| 056 | [x] | BE-07, BE-15 | Đối chiếu dẫn chứng sau khi chạy lại với fallback | `ace071f` |
| 057 | [x] | BE-02, BE-05 | Ghi hợp đồng đọc artifact, bổ sung fixture API | `961def3` |
| 058 | [x] | G0 | Ghi kết quả ngày 11/12 | commit này |

## Kiểm tra

- `python -m pytest -p no:cacheprovider --basetemp <thư-mục-tạm> --tb=line -q -ra` trên Python 3.12.13, PostgreSQL 16 riêng và ffprobe thật đạt **767 ca**, 3 skip, 1 cảnh báo. Các ca skip cần `sched_setaffinity`, `/proc` hoặc quyền tạo symlink. Cảnh báo đến từ giải mã UTF-8 stdout của tiến trình con trong `test_a_real_lock_timeout_reaches_metrics_in_another_process`. Ca này qua.
- Ruff lint và format đạt trên 206 tệp. Đã loại thư mục tạm cũ mà Windows chặn đọc. `python scripts/generate_openapi.py --check` đạt.
- Kiểm thử trọng tâm đạt trên cả 14 snapshot 044–057. Ca kiểm ngân sách dùng 1 và 100 cuộc họp. Ca PostgreSQL đối chiếu UUID dẫn chứng của tóm tắt với các đoạn mới sau khi chạy lại với fallback.
- Frontend `npm run typecheck` và 12 ca Vitest của `TranscriptApi`, `RemoteSummary` và `RemoteSummaryPolling` đều đạt. Chờ A xác nhận trực tiếp hành vi đọc trong PR.

[Hợp đồng trạng thái khi đọc cuộc họp](../../docs/backend/BE-05-2026-12-11.md).

[PR #110](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/110) từ `haquang` vào `main`, chờ nhóm trưởng review.
