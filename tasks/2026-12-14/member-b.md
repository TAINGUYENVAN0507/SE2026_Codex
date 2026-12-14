# 2026-12-14 · Member B · Nghiệm thu ứng viên

Nhánh `haquang`, 14 commit local theo lịch riêng của B, mục 087–100.
Mốc đầu ngày sau khi cập nhật từ PR #112 là `fcee697`. Tệp phân công được tạo
theo lịch đã duyệt do chưa có bản ngày 14/12. Dấu tick xác nhận phần việc
đã thực hiện, bao gồm ca thay thế và ghi nhận kết quả trượt.

Tệp mã nằm trong `backend/scripts/`, số đo và tài liệu nằm trong
[docs/backend/release-2026-12-14](../../docs/backend/release-2026-12-14/README.md).

| STT | Xong | Task ID | Việc | Tệp | Commit |
|---:|:---:|---|---|---|---|
| 087 | [x] | BE-03 | Nâng và hạ cấp bản sao có tóm tắt đã sửa và lịch sử | release_migrations.py | `1621d79` |
| 088 | [x] | BE-15, BE-16 | Kiểm tra vòng đời và dữ liệu từng đoạn bằng pipeline giả lập thay cho model thật | release_api.py, release_lab.py | `8e16783` |
| 089 | [x] | BE-10, BE-15 | Kiểm tra disabled và hai bản xuất giả lập thay cho model thật | release_api.py | `652c931` |
| 090 | [x] | BE-10, BE-16 | Theo dõi lỗi khóa qua API đến khi thử lại thành công | release_api.py | `9ae578f` |
| 091 | [x] | BE-11, BE-15 | Đối chiếu hai bản xuất, tham chiếu và lịch sử sau xung đột | release_api.py | `6ed97bf` |
| 092 | [x] | BE-05, BE-16 | Kiểm tra Range, MIME và 410 qua nginx | release_api.py | `a30b965` |
| 093 | [x] | BE-02, BE-15 | Kiểm tra Chromium với cấu hình riêng, lỗi và tắt tóm tắt | release_client.py, release_client.mjs | `cbd327d` |
| 094 | [x] | RE-018, AD-018, VT-018 | Ghi đủ 9 lượt và kiểm tra lại phân vị. Hai mức tải lớn trượt | raw.csv, matrix.csv, env.json | `723a005` |
| 095 | [x] | BE-03, BE-18 | Phục hồi DB và volume sang project khác rồi kiểm tra xóa | release_api.py | `cc4bc61` |
| 096 | [x] | BE-11, BE-17 | Kiểm tra 409, phiên bản và lịch sử sau khi API khởi động lại | release_api.py | `572b010` |
| 097 | [x] | BE-09, BE-18 | Kiểm tra hai tài khoản qua xử lý lại, xuất, nghe và xóa | release_api.py | `88ed285` |
| 098 | [x] | BE-15 | Ghi kiểm tra Linux, PostgreSQL và kiểu frontend | gates.md | `9739cb2` |
| 099 | [x] | BE-15, BE-16 | Đối chiếu tiêu chí phát hành và phân công phần còn mở | README.md | `7d0154c` |
| 100 | [x] | G0 | Chốt ngày 14/12 và đối chiếu lịch | member-b.md | commit này |

## Kiểm tra và giới hạn

- Từ `backend/`, Ruff check, format --check và `python scripts/generate_openapi.py --check` đạt. Windows loại thư mục .pytest-tmp cũ bị chặn quyền.
- `python -m pytest -q tests/unit/test_release_load.py tests/unit/test_load_harness.py` trên Windows có 45 đạt, 3 bỏ qua. [Lệnh, môi trường và lý do](../../docs/backend/release-2026-12-14/gates.md).
- Linux với PostgreSQL 16 và ffprobe thật, `python -m pytest -q --tb=line` có 794 đạt, 1 bỏ qua. Ca IPv4/IPv6 chạy riêng đạt. TypeScript, Vite và Chromium đạt.
- [ ] 088–089 gốc chờ C cung cấp môi trường có model và audio được phép. Chưa chứng minh ASR thật hay số lần gọi nhà cung cấp.
- [ ] B đo lại 239 và 247 client trên máy rảnh. Cả hai mức trượt 3/3 lượt, 40 client đạt 3/3.
- [ ] Chờ A xác nhận giao diện và export, C review, CI và quyết định phát hành. Không push, chưa mở PR mới.

Tính từ `6b99319` theo tác giả B, loại merge. 86 commit trước hôm nay và 14
commit trong ngày. Đối chiếu qua lịch sử đầy đủ vì nhánh đã cập nhật từ main
bằng fast-forward sau các PR, một số commit nằm ở nhánh cha thứ hai của merge.
