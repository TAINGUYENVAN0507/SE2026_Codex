"""PDF: nội dung theo biến thể, tiếng Việt, ngắt trang, tính lặp lại và không lộ nội dung ra log."""

import io
import logging
import unicodedata

import pytest
from pypdf import PdfReader

from app.services.export import MeetingExport, filename, to_pdf
from tests.unit.test_export_text import source

VIETNAMESE = "".join(
    unicodedata.normalize("NFC", base + mark + tone)
    for base, marks in {
        "a": ["", "\u0302", "\u0306"],
        "e": ["", "\u0302"],
        "o": ["", "\u0302", "\u031b"],
        "u": ["", "\u031b"],
        "i": [""],
        "y": [""],
    }.items()
    for mark in marks
    for tone in ["", "\u0300", "\u0301", "\u0303", "\u0309", "\u0323"]
)


def pages(content: bytes) -> list[str]:
    """Text của từng trang, gộp khoảng trắng vì chỗ xuống dòng do khổ giấy quyết định."""
    return [" ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(content)).pages]


def text(content: bytes) -> str:
    return " ".join(pages(content))


def meeting(**changes) -> MeetingExport:
    """Dữ liệu mẫu chung, thay một số phần."""
    values = source().model_dump()
    values.update(changes)
    return MeetingExport.model_validate(values)


def segment(index: int, content: str, speaker: str | None = "s1") -> dict:
    return {
        "id": f"seg{index:05d}",
        "start_sec": index * 5.0,
        "end_sec": index * 5.0 + 4,
        "text": content,
        "speaker_id": speaker,
        "ai_text": content,
        "ai_speaker_id": speaker,
    }


def test_current_variant_contains_every_section() -> None:
    result = text(to_pdf(source(), "current"))
    for expected in (
        "Đề án — cuộc họp",
        "Ngày họp: 25/10/2026",
        "Thời lượng: 00:01:30",
        "Tóm tắt Tổng quan đã sửa.",
        "Ý chính Chưa có ý chính.",
        "Chốt lịch. (Bằng chứng: 00:01:05 Chưa xác định)",
        "Công việc đã sửa",
        "Người nhận: Chưa giao · Hạn: Chưa có hạn · Hoàn thành",
        "Việc người dùng thêm",
        "Người nhận: Người phụ trách · Hạn: 30/10/2026 (thứ Sáu) · Chưa hoàn thành",
        "Người phụ trách 00:00:00 Nội dung đã sửa.",
        "Chưa xác định 00:01:05 Ý kiến thứ hai.",
        "Trang 1/1",
    ):
        assert expected in result
    assert "Bản AI gốc" not in result


def test_ai_original_variant_is_labelled_and_has_no_edited_content() -> None:
    result = text(to_pdf(source(), "ai_original"))
    for expected in ("Bản AI gốc", "Tổng quan AI.", "Công việc AI", "Nội dung gốc.", "Speaker 1"):
        assert expected in result
    for edited in ("Tổng quan đã sửa.", "Công việc đã sửa", "Việc người dùng thêm", "phụ trách"):
        assert edited not in result


def test_pdf_is_deterministic_and_leaves_input_untouched() -> None:
    data = source()
    before = data.model_dump()
    assert to_pdf(data) == to_pdf(data) == to_pdf(data)
    assert data.model_dump() == before


@pytest.mark.parametrize("letters", [VIETNAMESE + "đ", VIETNAMESE.upper() + "Đ"])
def test_every_vietnamese_letter_survives(letters: str) -> None:
    result = text(to_pdf(meeting(segments=[segment(0, " ".join(letters))])))
    assert set(letters) <= set(result)


def test_decomposed_vietnamese_renders_like_composed() -> None:
    sentence = "Quyết định được thống nhất"
    composed = meeting(segments=[segment(0, sentence)])
    decomposed = meeting(segments=[segment(0, unicodedata.normalize("NFD", sentence))])
    assert to_pdf(decomposed) == to_pdf(composed)


def test_long_transcript_spans_numbered_pages_in_order() -> None:
    lines = [f"Câu số {i} của cuộc họp dài." for i in range(400)]
    speakers = ["s1", None]
    result = pages(
        to_pdf(meeting(segments=[segment(i, t, speakers[i % 2]) for i, t in enumerate(lines)]))
    )
    assert len(result) > 5
    for number, page in enumerate(result, 1):
        assert f"Trang {number}/{len(result)}" in page
    joined = " ".join(result)
    positions = [joined.index(line) for line in lines]
    assert positions == sorted(positions)


def test_speaker_name_is_never_left_alone_at_the_bottom_of_a_page() -> None:
    speakers = ["s1", None]
    for padding in range(12):
        overview = "\n".join(["Một dòng."] * (padding + 1))
        summary = {
            "content": {"overview": overview, "key_points": [], "decisions": []},
            "ai_content": None,
        }
        content = to_pdf(
            meeting(
                summary=summary,
                segments=[segment(i, f"Câu {i}.", speakers[i % 2]) for i in range(60)],
            )
        )
        for page in pages(content):
            body = page.split(" Trang ")[0]
            assert not body.endswith(("Người phụ trách", "Chưa xác định", "Transcript"))


def test_consecutive_segments_of_one_speaker_share_a_name_line() -> None:
    result = text(
        to_pdf(meeting(action_items=[], segments=[segment(0, "Một."), segment(1, "Hai.")]))
    )
    assert "Người phụ trách 00:00:00 Một. 00:00:05 Hai." in result


def test_speaker_name_is_repeated_when_a_turn_continues_on_the_next_page() -> None:
    result = pages(to_pdf(meeting(segments=[segment(i, f"Câu {i}.") for i in range(120)])))
    assert len(result) > 2
    assert all(page.startswith("Người phụ trách 00:") for page in result[1:])


def test_segment_longer_than_a_page_is_not_cut() -> None:
    words = [f"từ{i}" for i in range(3000)]
    result = pages(to_pdf(meeting(segments=[segment(0, " ".join(words))])))
    assert len(result) > 2
    joined = " ".join(result)
    assert all(f"{word} " in f"{joined} " for word in words)


def test_word_wider_than_the_line_is_wrapped_instead_of_cut() -> None:
    word = "https://example.com/" + "".join(f"{i:04d}" for i in range(100))
    result = text(to_pdf(meeting(segments=[segment(0, word)])))
    assert word in result.replace(" ", "")


def test_segment_without_printable_text_keeps_its_own_line() -> None:
    segments = [segment(0, ""), segment(1, "\u200b"), segment(2, "Ba.")]
    page = PdfReader(io.BytesIO(to_pdf(meeting(segments=segments)))).pages[0]
    lines = [line.strip() for line in page.extract_text().splitlines()]
    start = lines.index("00:00:00")
    assert lines[start : start + 2] == ["00:00:00", "00:00:05"]
    assert " ".join(lines[start + 2 : start + 4]).startswith("00:00:10 Ba.")


def test_overview_keeps_its_paragraphs() -> None:
    summary = {
        "content": {"overview": "Đoạn một.\n\nĐoạn hai.", "key_points": [], "decisions": []},
        "ai_content": None,
    }
    page = PdfReader(io.BytesIO(to_pdf(meeting(summary=summary)))).pages[0]
    assert "Đoạn một.\nĐoạn hai." in page.extract_text()


def test_missing_data_uses_placeholders() -> None:
    values = source().model_dump()
    values.update(segments=[], summary=None, action_items=[], speakers=[])
    values["meeting"].update(meeting_date=None, duration_sec=None)
    result = text(to_pdf(MeetingExport.model_validate(values)))
    for expected in (
        "Ngày họp: Chưa có ngày",
        "Chưa có tóm tắt.",
        "Chưa có ý chính.",
        "Chưa có quyết định.",
        "Chưa có công việc.",
        "Chưa có transcript.",
    ):
        assert expected in result
    assert "Thời lượng" not in result


def test_markup_and_page_alias_are_printed_literally() -> None:
    raw = "<b>x</b> **đậm** __gạch__ {nb} [link](https://example.com)"
    content = to_pdf(meeting(segments=[segment(0, raw)]))
    assert raw in text(content)
    assert "/Annots" not in PdfReader(io.BytesIO(content)).pages[0]


def test_unsupported_characters_are_marked_and_never_logged(caplog) -> None:
    with caplog.at_level(logging.INFO):
        result = text(
            to_pdf(
                meeting(
                    segments=[segment(0, "Xong 👍🏽 rồi\x07\u200b 会議 \U0001f468\u200d\U0001f469")]
                )
            )
        )
    assert "Xong \ufffd\ufffd rồi \ufffd\ufffd \ufffd\ufffd" in result
    assert caplog.records == []


def test_needs_review_is_shown() -> None:
    values = source().model_dump()
    values["action_items"][0]["needs_review"] = True
    assert (
        text(to_pdf(MeetingExport.model_validate(values))).count("Hoàn thành · Cần kiểm tra") == 1
    )


def test_document_title_and_language_are_set() -> None:
    reader = PdfReader(io.BytesIO(to_pdf(source())))
    assert reader.metadata.title == "Đề án — cuộc họp"
    assert reader.trailer["/Root"]["/Lang"] == "vi-VN"


def test_pdf_filename() -> None:
    assert filename(source(), "pdf") == "de-an-cuoc-hop-2026-10-25.pdf"
