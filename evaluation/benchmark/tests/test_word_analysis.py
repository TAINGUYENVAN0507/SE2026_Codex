import word_analysis as w


def test_align_marks_each_reference_word():
    a = w.align("hôm nay họp lúc chín giờ", "hôm nay học chín giờ ạ")
    assert a.correct == (True, True, False, False, True, True)
    assert sorted(a.heard[2:4]) == ["", "học"]
    assert a.extra == ((6, "ạ"),)


def test_align_of_an_empty_output_loses_every_word():
    a = w.align("xin chào", "")
    assert (a.correct, a.heard, a.extra) == ((False, False), ("", ""), ())


def test_fusion_effect_counts_repaired_and_damaged_words():
    clip = w.Clip(
        reference="cuộc họp bắt đầu lúc chín giờ",
        before="của họp bắt đầu lúc chính giờ",
        second="cuộc họp bắt đâu lúc chính giờ",
        after="cuộc họp bắt đâu lúc chính giờ",
    )
    effect = w.fusion_effect([clip])
    assert (effect["words"], effect["repaired"], effect["damaged"]) == (7, 1, 1)
    assert (effect["both_right"], effect["both_wrong"]) == (4, 1)
    assert effect["repaired_pairs"] == [["của", "cuộc", 1]]
    assert effect["damaged_pairs"] == [["đầu", "đâu", 1]]
    # Whisper sai, Gipformer đúng: bản ghép chọn đúng 1/1. Ngược lại: giữ được 0/1.
    assert effect["only_second_right"] == {"words": 1, "kept_right": 1}
    assert effect["only_whisper_right"] == {"words": 1, "kept_right": 0}


def test_extra_words_heard_by_another_family_near_the_same_place():
    reference = "tôi đi làm mỗi ngày bằng xe buýt"
    hyps = {
        "after": "tôi thì đi làm mỗi ngày bằng xe buýt đấy",
        "qwen3-asr-1.7b": "tôi thì đi làm mỗi ngày bằng xe buýt",
        "phowhisper-large": "tôi đi làm mỗi ngày bằng cái xe buýt",
        "gipformer": "tôi thì đi làm mỗi ngày bằng xe buýt đấy",
    }
    found = w.shared_extras([(reference, hyps)], "after")
    # "đấy" chỉ có Gipformer cùng nghe, mà Gipformer là một nửa của bản ghép: không tính.
    assert found == {"extra": 2, "one_family": 1, "both_families": 0, "common": [["thì", 1]]}
