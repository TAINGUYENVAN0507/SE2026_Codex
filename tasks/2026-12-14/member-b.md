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

## Bổ sung sau mốc 100 · Ba đợt ổn định đã duyệt

Các mốc bên trên phản ánh thời điểm chốt lịch ban đầu tại `f3eea3d`. Phần bổ sung thuộc [PR #113](https://github.com/TAINGUYENVAN0507/SE2026_Codex/pull/113) từ `haquang` vào `main`, không tính lại lịch 100 commit. Không merge.

| Đợt | Xong | Task ID | Nội dung | Commit |
|---:|:---:|---|---|---|
| 1 | [x] | BE-18 | Kiểm tra lại upload trước khi xóa tài khoản | `77d29c6` |
| 1 | [x] | BE-13 | Ghi job và phản hồi retry trong cùng giao dịch | `672531a` |
| 1 | [x] | BE-13 | Đối chiếu hai phiên retry cùng key | `e25b228` |
| 1 | [x] | BE-04 | Phục hồi khi mất xác nhận upload | `7132587` |
| 2 | [x] | BE-18 | Xóa theo lô PostgreSQL | `ae85d36` |
| 2 | [x] | BE-18 | Chặn tăng số truy vấn và kiểm tra lỗi giữa lô | `af977cc` |
| 2 | [x] | BE-04 | Gộp kiểm tra tệp trùng đang chạy | `6cfee09` |
| 2 | [x] | BE-16 | Cố định số process và thêm WAV khác nhau | `76d6ee5` |
| 2 | [x] | BE-16 | Đo tải liên tục và bộ nhớ | `8535551` |
| 3 | [x] | BE-15 | Chạy ASR thật, xuất và xóa | `7637946` |
| 3 | [x] | BE-10 | Kiểm chứng summarize ngoại tuyến | `6f11f2d` |
| 3 | [x] | BE-15 | Tự động hóa chín ca nghiệm thu | `11a9e82` |
| 3 | [x] | BE-16 | Thêm kiểm tra OpenAPI và Compose cho PR | `cd7dfab` |
| 3 | [x] | BE-16 | Ghi bằng chứng tải, ASR và hướng dẫn khôi phục | `423f0e9` |
| 3 | [x] | G0 | Đối chiếu ba đợt ngoài lịch 100 | commit này |

- [x] Bổ sung cho 088–089 bằng ASR thật trên CPU với mẫu tổng hợp, LLM tắt. Chưa đánh giá GPU, chất lượng nhận dạng hoặc tách người nói bằng model cần quyền truy cập.
- [x] Linux cục bộ và CI đều đạt 807/807 tại `cd7dfab`. GitHub đạt 18/18 kiểm tra gồm chín ca trong job release. Sau mốc này chỉ bổ sung tài liệu và số đo.
- [x] Đo 16 lượt với bốn process sinh tải và tính lại p95 trên 30.760 phản hồi. Xem [kết quả và giới hạn](../../docs/backend/stability-2026-12-14/README.md).
- [ ] Chưa đạt ngưỡng ở 239 và 247 client kể cả khi dừng các bài thử khác. Cần đo trên cấu hình triển khai trước khi phát hành.
- [ ] Chờ A và C xác nhận phạm vi phụ trách, nhóm trưởng review PR và quyết định phát hành.
