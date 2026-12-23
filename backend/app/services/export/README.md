# Module export (FE-15)

Owner: A; B review việc gọi từ router. Hàm thuần `MeetingExport -> bytes` không
đọc DB hoặc mạng; riêng PDF đọc font đóng gói trong `fonts/`. Router của B tập hợp DTO, xác thực owner và transcript
ready trước khi gọi. Không đưa ORM, password, đường dẫn audio vào DTO.

`to_json(dto, variant)` xuất schema 1.1, UTF-8, thứ tự key cố định; speaker được
sắp theo ID, segment theo thời gian/ID, công việc theo ID. Không thêm timestamp
thời điểm tải. `ai_original` dùng text/speaker AI, tên speaker mặc định và summary
AI. Công việc người dùng thêm hoặc thiếu AI original không có trong bản AI gốc;
trạng thái công việc AI gốc là open. Không fallback sang nội dung đã sửa.

Sinh schema (từ `backend/`): `uv run python -m app.services.export`.
Kiểm drift: `uv run python -m app.services.export --check`.
CLI là nơi duy nhất đọc/ghi schema, không nằm trong serializer.

Test: `uv run pytest tests/unit/test_export*.py`. `jsonschema` (MIT, dev dependency)
xác nhận output hợp lệ theo schema; fixture golden chỉ chứa dữ liệu mẫu tự viết.
Endpoint export hiện là stub của B; module này không tự query DB hoặc thay router.

`to_txt()` xuất tóm tắt, ý chính, quyết định, công việc và mỗi segment một dòng `[hh:mm:ss] Người nói: text`.
`to_markdown()` thêm tiêu đề, ngày họp, tóm tắt, ý chính, quyết định và bảng công
việc. Giá trị null dùng “Chưa xác định”, “Chưa giao”, “Chưa có hạn”. Text được
escape trước khi đưa vào Markdown, xuống dòng trong segment được gộp để không
phá dòng TXT/bảng. `filename(dto, fmt)` trả slug ASCII + ngày, chỉ hỗ trợ các định dạng trong `FORMATS`
(txt, json, md, pdf); router và `GET /config` dùng chung danh sách này.

FE-18: mỗi ý chính, quyết định và công việc trong TXT/Markdown có dẫn chứng
`(Bằng chứng: hh:mm:ss Tên người nói; ...)`. Thiếu evidence hoặc id không còn
thì ghi `(Chưa có bằng chứng, cần kiểm tra)`; không tạo mốc giả. Bản AI gốc
dùng evidence/needs_review của `ai_original`, speaker AI và tên mặc định.
Schema 1.1 thêm `evidence_segment_ids=[]`, `needs_review=false` vào công việc;
chữ ký bốn hàm xuất/tên file không đổi. B cần review contract và truyền các field này.

`to_pdf()` (`pdf.py`) dựng biên bản khổ A4 bằng [fpdf2](https://py-pdf.github.io/fpdf2/)
(LGPL-3.0, Python thuần), cùng nội dung và nhãn thiếu dữ liệu với Markdown; ngày viết
`dd/mm/yyyy`, thời hạn gốc ghi trong ngoặc, các đoạn liền nhau của một người chung một dòng tên.
- Font Noto Sans 2.004 (OFL-1.1, `fonts/OFL.txt`) nằm trong repo để không phụ thuộc máy chủ.
  Ký tự font không có (emoji, chữ Hán) in thành `�`; bản TXT, Markdown, JSON vẫn giữ nguyên.
- fpdf2 ghi ký tự thiếu ra log và fontTools ghi tên chữ cái ở mức INFO. Cả hai là nội dung cuộc
  họp, nên `printable()` thay trước và logger `fontTools.subset` chỉ để WARNING.
- `CreationDate` cố định 1970-01-01 để xuất lại cùng dữ liệu ra cùng byte (RT-13).
