"""Biên bản PDF khổ A4 để in và gửi, dựng bằng fpdf2 với font Noto Sans đóng gói sẵn."""

import logging
import unicodedata
from datetime import UTC, date, datetime
from pathlib import Path

from fpdf import FPDF

from .models import ExportAction, ExportDocument, MeetingExport, SummaryPoint, Variant
from .serializers import _evidence, document, timestamp

FONTS = Path(__file__).parent / "fonts"
FONT = "NotoSans"
INK = (32, 34, 38)
MUTED = (99, 107, 120)
ACCENT = (182, 56, 22)
MARGIN_MM = 20
LINE_MM = 5.6
TIME_COLUMN_MM = 19
# fpdf2 thay chuỗi này bằng tổng số trang. Là ký tự điều khiển nên không trùng nội dung cuộc họp:
# `printable` đã bỏ mọi ký tự điều khiển, còn mặc định `{nb}` thì người dùng gõ được.
TOTAL_PAGES = "\x01\x01"
# fontTools ghi tên từng chữ cái có trong tài liệu ở mức INFO, là mức log của backend.
logging.getLogger("fontTools.subset").setLevel(logging.WARNING)

STATUS = {"open": "Chưa hoàn thành", "done": "Hoàn thành", "cancelled": "Đã hủy"}


class _Minutes(FPDF):
    """Trang A4 có số trang ở chân và các kiểu chữ của biên bản."""

    def __init__(self, title: str) -> None:
        super().__init__(format="A4")
        self.add_font(FONT, "", FONTS / "NotoSans-Regular.ttf")
        self.add_font(FONT, "B", FONTS / "NotoSans-Bold.ttf")
        self._supported = set(self.fonts[FONT.lower()].cmap) & set(
            self.fonts[f"{FONT.lower()}B"].cmap
        )
        self.set_margins(MARGIN_MM, MARGIN_MM)
        self.set_auto_page_break(True, margin=MARGIN_MM)
        self.alias_nb_pages(TOTAL_PAGES)
        self.set_title(self.printable(title))
        self.set_lang("vi-VN")
        # Ngày cố định: xuất lại cùng dữ liệu phải ra cùng byte, như các định dạng khác.
        self.set_creation_date(datetime(1970, 1, 1, tzinfo=UTC))
        self.add_page()

    def footer(self) -> None:
        self.set_y(-MARGIN_MM + 5)
        self.style(8, color=MUTED)
        self.cell(0, 5, f"Trang {self.page_no()}/{TOTAL_PAGES}", align="R")

    def printable(self, value: str) -> str:
        """Gộp khoảng trắng, đánh dấu ký tự font không có.

        fpdf2 ghi ký tự thiếu ra log, tức là ghi nội dung cuộc họp, nên phải thay trước.
        """
        result = []
        for char in unicodedata.normalize("NFC", " ".join(value.split())):
            if unicodedata.category(char) in ("Cc", "Cf"):
                continue
            if ord(char) in self._supported:
                result.append(char)
            elif unicodedata.category(char) != "Mn":
                result.append("\ufffd")
        return "".join(result)

    def style(self, size: float, *, bold: bool = False, color: tuple[int, int, int] = INK) -> None:
        self.set_font(FONT, "B" if bold else "", size)
        self.set_text_color(*color)

    def text_block(self, value: str, *, indent: float = 0, height: float = LINE_MM) -> None:
        self.set_x(self.l_margin + indent)
        self.multi_cell(0, height, self.printable(value), align="L", new_x="LMARGIN", new_y="NEXT")

    def keep_together(self, height: float) -> None:
        """Sang trang trước nếu phần sắp in không đủ chỗ, để tên không nằm trơ ở cuối trang."""
        if self.will_page_break(height):
            self.add_page()

    def heading(self, value: str) -> None:
        self.keep_together(4 + 8 + 3 * LINE_MM)
        self.ln(4)
        self.style(13, bold=True, color=ACCENT)
        self.text_block(value, height=8)
        self.style(10.5)

    def note(self, value: str, indent: float = 0) -> None:
        self.style(8.5, color=MUTED)
        self.text_block(value, indent=indent, height=4.6)
        self.style(10.5)

    def bullet(self) -> None:
        self.keep_together(2 * LINE_MM)
        self.cell(5, LINE_MM, "•")


def to_pdf(meeting: MeetingExport, variant: Variant = "current") -> bytes:
    """Biên bản PDF gồm tóm tắt, quyết định, công việc và transcript, cùng nội dung với Markdown."""
    data = document(meeting, variant)
    pdf = _Minutes(data.meeting.title)
    _header(pdf, data)

    pdf.heading("Tóm tắt")
    overview = data.summary.overview if data.summary else ""
    for paragraph in [line for line in overview.splitlines() if line.strip()] or [
        "Chưa có tóm tắt."
    ]:
        pdf.text_block(paragraph)
    _points(pdf, data, "Ý chính", data.summary.key_points if data.summary else [])
    _points(pdf, data, "Quyết định", data.summary.decisions if data.summary else [])

    pdf.heading("Công việc")
    for item in data.action_items:
        _action(pdf, data, item)
    if not data.action_items:
        pdf.text_block("Chưa có công việc.")

    _transcript(pdf, data)
    return bytes(pdf.output())


def _date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def _header(pdf: _Minutes, data: ExportDocument) -> None:
    info = data.meeting
    pdf.style(18, bold=True)
    pdf.text_block(info.title, height=9)
    pdf.ln(1)
    details = [f"Ngày họp: {_date(info.meeting_date) if info.meeting_date else 'Chưa có ngày'}"]
    if info.duration_sec is not None:
        details.append(f"Thời lượng: {timestamp(info.duration_sec)}")
    if data.variant == "ai_original":
        details.append("Bản AI gốc")
    pdf.note(" · ".join(details))


def _points(pdf: _Minutes, data: ExportDocument, title: str, points: list[SummaryPoint]) -> None:
    pdf.heading(title)
    for point in points:
        pdf.bullet()
        pdf.text_block(point.text, indent=5)
        pdf.note(_evidence(data, point.evidence_segment_ids), indent=5)
        pdf.ln(1)
    if not points:
        pdf.text_block(f"Chưa có {title.lower()}.")


def _action(pdf: _Minutes, data: ExportDocument, item: ExportAction) -> None:
    due = _date(item.due_date) if item.due_date else "Chưa có hạn"
    if item.due_date_text:
        due += f" ({item.due_date_text})"
    details = [f"Người nhận: {item.assignee_name or 'Chưa giao'}", f"Hạn: {due}"]
    details.append(STATUS[item.status])
    if item.needs_review:
        details.append("Cần kiểm tra")
    pdf.bullet()
    pdf.text_block(item.description, indent=5)
    pdf.note(" · ".join(details), indent=5)
    pdf.note(_evidence(data, item.evidence_segment_ids), indent=5)
    pdf.ln(1)


def _transcript(pdf: _Minutes, data: ExportDocument) -> None:
    pdf.heading("Transcript")
    names = {speaker.id: speaker.name for speaker in data.speakers}
    previous = None
    for segment in data.segments:
        name = names.get(segment.speaker_id, "Chưa xác định")
        # Lặp lại tên ở đầu trang mới, để đọc từng tờ giấy vẫn biết ai đang nói.
        if name != previous or pdf.will_page_break(LINE_MM):
            pdf.keep_together(1.5 + 2 * LINE_MM)
            pdf.ln(1.5)
            pdf.style(10.5, bold=True)
            pdf.text_block(name)
            previous = name
        pdf.style(8.5, color=MUTED)
        pdf.cell(TIME_COLUMN_MM, LINE_MM, timestamp(segment.start_sec))
        pdf.style(10.5)
        pdf.text_block(segment.text, indent=TIME_COLUMN_MM)
    if not data.segments:
        pdf.text_block("Chưa có transcript.")
