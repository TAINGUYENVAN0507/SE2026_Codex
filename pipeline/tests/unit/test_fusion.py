"""Test ghép hai bản nhận dạng từng từ. Không cần model."""

import time
from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from meeting_pipeline.engines.fusion import fuse
from meeting_pipeline.stages.asr_post import (
    RawSegment,
    RawWord,
    filter_hallucinations,
    normalize_segments,
)


def words(text: str, start: float = 0.0, step: float = 0.3, p: float = 0.9) -> tuple[RawWord, ...]:
    return tuple(
        RawWord(w=f" {w}", s=start + i * step, e=start + (i + 1) * step, p=p)
        for i, w in enumerate(text.split())
    )


def segment(text: str, start: float = 0.0, **kw) -> RawSegment:
    ws = words(text, start, **kw)
    return RawSegment(start=ws[0].s, end=ws[-1].e, text=f" {text}", avg_logprob=-0.2, words=ws)


def texts(whisper: str, heard: str) -> str:
    return " ".join(s.text.strip() for s in fuse([segment(whisper)], words(heard)))


def test_vietnamese_words_come_from_second_model_punctuation_and_case_stay():
    assert texts("Của học ngày hôm nay, tập trung.", "cuộc họp ngày hôm nay tập trung") == (
        "Cuộc họp ngày hôm nay, tập trung."
    )


def test_digits_and_foreign_names_stay_with_whisper():
    assert texts("họp lúc 9h30 thứ Hai", "họp lúc chín giờ ba mươi thứ hai") == (
        "họp lúc 9h30 thứ Hai"
    )
    assert texts("anh dùng Docker nhé", "anh dùng đốc cơ nhé") == "anh dùng Docker nhé"
    assert texts("có 17 tiếc học", "có mười bảy tiết học") == "có 17 tiết học"


def test_identical_words_leave_the_segment_untouched():
    seg = segment("Chào cả nhà, hoà bình.")
    # Khác cách đặt dấu thanh (hoà, hòa) không phải là khác từ.
    assert fuse([seg], words("chào cả nhà hòa bình")) == [seg]


def test_replacement_with_different_length_keeps_time_order_and_bounds():
    seg = segment("Tôi xin trương trình hôm qua.", start=5.0)
    [out] = fuse([seg], words("tôi xin trình bày chương trình hôm qua", start=5.0, step=0.26))
    assert out.text == "Tôi xin trình bày chương trình hôm qua."
    assert (out.start, out.end) == (seg.start, seg.end)
    times = [(w.s, w.e) for w in out.words]
    assert times == sorted(times)
    assert all(seg.start <= s <= e <= seg.end for s, e in times)
    [clean] = normalize_segments([out], 60.0)
    assert clean.text == out.text and [w.w for w in clean.words] == out.text.split()


def test_disagreement_keeps_whisper_probability():
    """Hai model nghe khác nhau thì độ tin cậy không được tăng lên."""
    seg = segment("giả xuất", p=0.3)
    [out] = fuse([seg], words("rà soát"))
    assert [w.p for w in out.words] == [0.3, 0.3]


def test_words_stay_in_their_own_segment():
    out = fuse(
        [segment("chào các bản", 0.0), segment("mời cô nhi", 1.0)],
        (*words("chào các bạn", 0.0), *words("mời cô nhi", 1.0)),
    )
    assert [s.text for s in out] == ["chào các bạn", " mời cô nhi"]


def test_silence_of_second_model_does_not_erase_whisper():
    """Gipformer không ra chữ nào ở một đoạn dài: giữ nguyên lời của Whisper."""
    first, second = segment("chào các bản", 0.0), segment("đoạn này chỉ có một máy nghe được", 20.0)
    out = fuse([first, second], words("chào các bạn", 0.0))
    assert out[1] == second


def test_far_apart_words_are_never_matched():
    out = fuse([segment("mời cô ngọc", 0.0)], words("mời cô lan", 30.0))
    assert out[0].text.strip() == "mời cô ngọc"


def test_inserted_words_use_the_pause_after_the_word():
    ws = words("dạ vâng ạ?", step=0.2)
    late = RawWord(w=" anh", s=2.0, e=2.2, p=0.9)
    seg = RawSegment(start=0, end=2.2, text=" dạ vâng ạ? anh", words=(*ws, late))
    [out] = fuse([seg], [*ws, RawWord(" em", 1.0, 1.2), RawWord(" chào", 1.2, 1.4), late])
    # Có quãng nghỉ trước "em" nên dấu hỏi ở lại, "em" mở câu mới.
    assert out.text == "dạ vâng ạ? Em chào anh"
    assert out.words[2] == ws[2] and out.words[5] == late
    assert [w.s for w in out.words[3:5]] == pytest.approx([1.0, 1.2])


def test_inserted_word_without_a_pause_stays_in_the_sentence():
    ws = words("trồng cây cao.")
    seg = RawSegment(start=0, end=0.9, text=" trồng cây cao.", words=ws)
    [out] = fuse([seg], [*ws, RawWord(" su", 0.95, 1.2)])
    assert out.text == "trồng cây cao su."
    assert out.end >= out.words[-1].e >= 1.0


def test_inserted_words_do_not_run_into_the_next_segment():
    first, second = segment("mời cô", 0.0), segment("vâng ạ", 0.7)
    out = fuse([first, second], [*first.words, RawWord(" nhi", 0.5, 0.9), *second.words])
    assert out[0].text == "mời cô nhi" and out[1] == second
    assert out[0].end <= second.start


def test_dropped_word_leaves_its_punctuation_and_sentence_case():
    seg = segment("Ờ của học xong. Thì mời anh.", p=0.5)
    [out] = fuse([seg], words("cuộc họp xong mời anh"))
    assert out.text == "Cuộc họp xong. Mời anh."


def test_words_whisper_is_sure_of_are_not_dropped():
    heard = words("một thành phố tên plata cũ")
    [out] = fuse([segment("một thành phố tên La Plata cũ", p=0.95)], heard)
    assert out.text.strip() == "một thành phố tên La Plata cũ"


def test_invented_word_of_second_model_is_ignored():
    assert texts("xung đột biên giới tin muốn", "xung đột biên giới điềuri muốn") == (
        "xung đột biên giới tin muốn"
    )


def test_comma_does_not_split_an_inserted_word():
    ws = words("so sánh đa dạng, tiện hơn")
    heard = [*ws[:4], RawWord(" và", 1.2, 1.25), RawWord(" hoàn", 1.25, 1.3), *ws[4:]]
    seg = RawSegment(start=0, end=1.8, text=" so sánh đa dạng, tiện hơn", words=ws)
    assert fuse([seg], heard)[0].text == "so sánh đa dạng và hoàn tiện hơn"


FABRICATED = "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn"


def test_speech_under_a_fabricated_segment_is_recovered():
    segments = [
        segment("Mời cô nhi.", 0.0),
        replace(segment(FABRICATED, 2.0), compression_ratio=9.0),
        segment("Cảm ơn cô.", 9.0),
    ]
    spoken = words("cô gửi tư liệu trước tuần tám", 2.5, step=0.4)
    out = fuse(segments, [*words("mời cô nhi"), *spoken, *words("cảm ơn cô", 9.0)])
    assert [s.text.strip() for s in out] == [
        "Mời cô nhi.",
        "Cô gửi tư liệu trước tuần tám",
        "Cảm ơn cô.",
    ]
    assert [w.s for w in out[1].words] == [w.s for w in spoken]
    kept, warnings = filter_hallucinations(normalize_segments(out, 60.0))
    assert len(kept) == 3 and warnings == []


@pytest.mark.parametrize("spoken", [words("nhé", 3.0), words("a ờ ơ ư", 2.5, p=0.3), ()])
def test_fabricated_segment_stays_for_the_filter_when_nothing_sure_was_heard(spoken):
    segments = [segment("Mời cô nhi.", 0.0), segment(FABRICATED, 2.0)]
    out = fuse(segments, [*words("mời cô nhi"), *spoken])
    assert out == segments
    kept, _ = filter_hallucinations(normalize_segments(out, 60.0))
    assert [s.text for s in kept] == ["Mời cô nhi."]


def test_nothing_to_fuse():
    plain = RawSegment(start=0, end=2, text="không có mốc từng từ")
    assert fuse([], words("a b")) == []
    assert fuse([plain], words("a b")) == [plain]
    assert fuse([segment("xin chào")], ()) == [segment("xin chào")]


def test_one_hour_meeting_is_fast():
    line = "của học ngày hôm nay tập trung vào hai nội dung chính"
    other = "cuộc họp ngày hôm nay tập trung vào hai nội dung chính"
    segments = [segment(line, i * 3.5) for i in range(1000)]
    heard = [w for i in range(1000) for w in words(other, i * 3.5)]
    start = time.perf_counter()
    out = fuse(segments, heard)
    assert time.perf_counter() - start < 10
    assert all(s.text.startswith("cuộc họp ngày") for s in out)


VOCABULARY = ["cuộc", "họp", "Của", "học.", "17", "Docker", "vâng,", "ạ?", "-", "điềuri", "cô"]


@st.composite
def spoken_words(draw):
    """Từ bất kỳ với mốc thời gian tăng dần, có chỗ sát nhau và chỗ nghỉ dài."""
    result, at = [], 0.0
    for w in draw(st.lists(st.sampled_from(VOCABULARY), max_size=25)):
        at += draw(st.sampled_from([0.0, 0.05, 0.4, 5.0]))
        length = draw(st.sampled_from([0.0, 0.1, 0.3]))
        p = draw(st.sampled_from([None, 0.2, 0.95]))
        result.append(RawWord(w=f" {w}", s=at, e=at + length, p=p))
        at += length
    return result


@settings(max_examples=300, deadline=None)
@given(spoken_words(), st.integers(1, 6), spoken_words())
def test_any_input_gives_a_valid_ordered_transcript(ref, size, heard):
    groups = [tuple(ref[i : i + size]) for i in range(0, len(ref), size)]
    segments = [
        RawSegment(start=g[0].s, end=g[-1].e, text="".join(w.w for w in g), words=g) for g in groups
    ]
    out = fuse(segments, heard)
    assert len(out) == len(segments)
    for before, after in zip(segments, out, strict=True):
        times = [t for w in after.words for t in (w.s, w.e)]
        assert times == sorted(times)
        assert after.start == before.start and after.end >= before.end
        # Số và từ nước ngoài của Whisper không bao giờ mất hay bị sửa.
        for kept in ("17", "Docker"):
            assert after.text.count(kept) == before.text.count(kept)
    for n, following in enumerate(out[1:]):
        assert out[n].end <= max(following.start, segments[n].end)
    normalize_segments(out, 1000.0)
