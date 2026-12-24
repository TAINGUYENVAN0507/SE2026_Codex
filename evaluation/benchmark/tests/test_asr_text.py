from asr_split import split_by_clip
from asr_text import leftover_digits, marks_per_100_words, verbatim_errors


def test_words_go_to_the_clip_that_holds_their_midpoint():
    spans = [("a", 0.0, 5.0), ("b", 6.0, 9.0)]
    words = [("một", 0.5, 0.9), ("hai", 4.8, 5.1), ("ba", 5.9, 6.4), ("bốn", 8.0, 8.5)]
    assert split_by_clip(words, spans) == {"a": "một hai", "b": "ba bốn"}


def test_words_in_a_gap_go_to_the_nearest_clip():
    spans = [("a", 0.0, 5.0), ("b", 7.0, 9.0)]
    words = [("x", 5.1, 5.3), ("y", 6.6, 6.8)]
    assert split_by_clip(words, spans) == {"a": "x", "b": "y"}


def test_a_clip_without_words_is_kept_as_empty():
    assert split_by_clip([], [("a", 0.0, 5.0)]) == {"a": ""}


def test_verbatim_counts_case_punctuation_and_digits():
    ref = "Năm 2026, Hà Nội."
    assert verbatim_errors(ref, "Năm 2026, Hà Nội.") == (0, 6)
    # Sai: chữ hoa ×3, "2026" đọc thành bốn từ, thiếu dấu phẩy và dấu chấm.
    errors, total = verbatim_errors(ref, "năm hai không hai sáu hà nội")
    assert total == 6
    assert errors >= 6


def test_marks_are_counted_against_words():
    assert marks_per_100_words(["Xin chào, anh. Vâng ạ?"]) == 60.0
    assert marks_per_100_words(["xin chào anh"]) == 0.0
    assert marks_per_100_words([""]) == 0.0


def test_decimal_points_are_not_marks():
    assert marks_per_100_words(["giá 3.5 triệu"]) == 0.0


def test_leftover_digits_counts_tokens_the_normalizer_did_not_read_out():
    assert leftover_digits("dài 5km và 20 người") == 1
