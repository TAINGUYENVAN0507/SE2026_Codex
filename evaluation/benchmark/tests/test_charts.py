import xml.etree.ElementTree as ET

import charts

DATA = {
    "before_after": {
        s: {"clips": 10, "rate_a": 0.1, "rate_b": 0.0625, "relative": 0.375}
        for s in ("fleurs", "vimd", "noisy")
    },
    "models": {
        "scores": {"vimd": {"before": {"wer": 0.12, "clips": 10}, "x": {"wer": 0.07, "clips": 10}}},
        "ranks": {"vimd": ["x", "before"]},
        "facts": {
            "before": {"rtf": 0.028, "failures": []},
            "x": {"rtf": 0.056, "failures": ["K3", "K4", "K5"]},
        },
        "pick": {"system": "before"},
    },
}
NAMES = {"before": "Whisper large-v3-turbo", "x": "Model X"}


def words(svg: str) -> list[str]:
    return [
        "".join(node.itertext()) for node in ET.fromstring(svg).iter() if node.tag[-4:] == "text"
    ]


def test_before_after_chart_prints_the_measured_numbers():
    text = words(charts.before_after(DATA))
    assert text.count("10,00 %") == text.count("6,25 %") == text.count("giảm 37,5 % số lỗi") == 3


def test_model_chart_names_what_each_model_lacks_and_the_chosen_one():
    text = words(charts.models(DATA, NAMES))
    assert "thiếu mốc từng từ, dấu câu, giấy phép mở" in text
    assert "đủ tiêu chí, được chọn" in text
    assert text.index("Model X") < text.index("Whisper large-v3-turbo")
