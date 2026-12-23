"""Ghép hai bản nhận dạng của cùng một audio thành một transcript, từng từ một.

`fuse()` nhận kết quả Whisper (có dấu câu, chữ hoa, chữ số) và danh sách từ của model thứ hai
(Gipformer: chỉ có từ tiếng Việt viết thường). Whisper là khung: segment, mốc thời gian, dấu câu
và chữ hoa luôn của Whisper. Chỗ hai bản khác nhau:

- Từ của Whisper có chữ số hoặc không phải âm tiết tiếng Việt (tên nước ngoài): giữ Whisper.
- Còn lại lấy từ của model thứ hai, trừ khi đó không phải âm tiết tiếng Việt.
- Model thứ hai không nghe thấy từ của Whisper: chỉ bỏ khi Whisper cũng không chắc
  (`KEEP_PROBABILITY`) và không quá `MAX_DROP` từ liền nhau.
- Từ model thứ hai nghe thêm chỉ được chèn cạnh một từ của Whisper cách không quá `MAX_SHIFT_SEC`.

Segment không đổi từ nào thì trả nguyên. Hàm thuần, deterministic, không gọi model.
"""

from __future__ import annotations

import functools
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import replace

from meeting_pipeline.stages.asr_post import RawSegment, RawWord

# Hai model lệch mốc thời gian vài trăm ms; xa hơn mức này thì không thể là cùng một từ.
MAX_SHIFT_SEC = 3.0
# Số từ liền nhau tối đa của Whisper được bỏ khi model thứ hai không nghe thấy.
MAX_DROP = 2
# Whisper chắc từ mức này trở lên thì không bỏ từ, kể cả khi model thứ hai không nghe thấy.
KEEP_PROBABILITY = 0.9

_TONES = "\u0300\u0301\u0303\u0309\u0323"  # huyền, sắc, ngã, hỏi, nặng
_SYLLABLE = re.compile(
    r"(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?"
    r"(uye|uya|uay|uoi|uou|ieu|yeu|oai|oay|oeo|ia|ie|ye|ai|ao|au|ay|eo|eu|iu|oa|oe|oi|oo|"
    r"ua|ue|ui|uo|uu|uy|[aeiouy])(ch|ng|nh|[cmnpt])?"
)
# Từ hay gặp khi đọc một con số, giờ giấc, phần trăm: "9h30" ứng với "chín giờ ba mươi".
_NUMBER_TEXT = (
    "không một hai ba bốn tư năm sáu bảy bẩy tám chín mười mươi mốt lăm nhăm linh lẻ trăm "
    "nghìn ngàn triệu tỷ tỉ phẩy chấm phần rưỡi giờ phút giây độ"
)
_NUMBER_WORDS = frozenset(_NUMBER_TEXT.split())
_SENTENCE_END = (".", "?", "!", "…")


@functools.lru_cache(maxsize=65536)
def _key(word: str) -> str:
    """Khóa so khớp: chữ thường, bỏ dấu câu, không phụ thuộc chỗ đặt dấu thanh hay i/y cuối."""
    chars = unicodedata.normalize("NFD", word.lower())
    tones = "".join(c for c in chars if c in _TONES)
    base = "".join(c for c in chars if c not in _TONES and unicodedata.category(c)[0] in "LMN")
    return re.sub(r"(?<=[bcdđghklmnprstvx])y$", "i", base) + tones


@functools.lru_cache(maxsize=65536)
def _has_digit(word: str) -> bool:
    return any(c.isdigit() for c in word)


@functools.lru_cache(maxsize=65536)
def _is_syllable(word: str) -> bool:
    chars = unicodedata.normalize("NFD", word.lower()).replace("đ", "d")
    return _SYLLABLE.fullmatch("".join(c for c in chars if "a" <= c <= "z")) is not None


def _protected(word: str) -> bool:
    return _has_digit(word) or not _is_syllable(word)


def _is_number_word(word: str) -> bool:
    return _strip(word)[1].lower() in _NUMBER_WORDS


@functools.lru_cache(maxsize=65536)
def _strip(word: str) -> tuple[str, str, str]:
    """Tách (phần trước, lõi, phần sau): khoảng trắng và dấu câu bao quanh từ."""
    core = [i for i, c in enumerate(word) if c.isalnum() or unicodedata.category(c)[0] == "M"]
    if not core:
        return word, "", ""
    return word[: core[0]], word[core[0] : core[-1] + 1], word[core[-1] + 1 :]


def _insert_cost(prev: str | None, heard: str) -> float:
    """Giá của một từ model thứ hai nghe thêm ngay sau từ `prev` của Whisper.

    Rẻ khi `prev` là số ("17" ứng với "mười bảy") hoặc từ nước ngoài ("Docker" ứng với
    "đốc cơ"): các từ này là phần còn lại của cách đọc, không phải từ Whisper bỏ sót.
    """
    if prev is None:
        return 1.0
    if _has_digit(prev):
        return 0.1 if _is_number_word(heard) else 1.0
    return 1.0 if _is_syllable(prev) else 0.5


# Bước căn: (vị trí từ Whisper hoặc None, vị trí từ model thứ hai hoặc None).
_Pair = tuple[int | None, int | None]


def _align(ref: Sequence[RawWord], heard: Sequence[RawWord]) -> list[_Pair]:
    """Căn hai chuỗi từ với tổng chi phí nhỏ nhất, chỉ xét các từ gần nhau về thời gian.

    Dải thời gian giữ chi phí tuyến tính theo độ dài cuộc họp, và chặn việc ghép một từ với
    từ giống hệt ở chỗ khác. `start[i]` là cột đầu tiên được tính ở hàng i.
    """
    n, m = len(ref), len(heard)
    times = [w.s for w in heard]
    ref_keys, heard_keys = [_key(w.w) for w in ref], [_key(w.w) for w in heard]

    end = bisect_right(times, ref[0].s + MAX_SHIFT_SEC)
    start = [0]
    rows = [[float(j) for j in range(end + 1)]]
    for i in range(1, n + 1):
        word = ref[i - 1]
        lo = min(max(bisect_left(times, word.s - MAX_SHIFT_SEC), start[-1]), end)
        hi = m if i == n else max(end, bisect_right(times, word.s + MAX_SHIFT_SEC))
        above, above_lo = rows[-1], start[-1]
        row: list[float] = []
        for j in range(lo, hi + 1):
            k = j - above_lo
            best = above[k] + 1.0 if k < len(above) else float("inf")
            if 0 < k <= len(above) and abs(times[j - 1] - word.s) <= MAX_SHIFT_SEC:
                same = ref_keys[i - 1] == heard_keys[j - 1]
                best = min(best, above[k - 1] + (0.0 if same else 1.0))
            if row:
                best = min(best, row[-1] + _insert_cost(word.w, heard[j - 1].w))
            row.append(best)
        rows.append(row)
        start.append(lo)
        end = hi

    pairs: list[_Pair] = []
    i, j = n, m
    while i or j:
        here = rows[i][j - start[i]]
        if i and j:
            k = j - 1 - start[i - 1]
            if 0 <= k < len(rows[i - 1]) and abs(times[j - 1] - ref[i - 1].s) <= MAX_SHIFT_SEC:
                same = ref_keys[i - 1] == heard_keys[j - 1]
                if here == rows[i - 1][k] + (0.0 if same else 1.0):
                    i, j = i - 1, j - 1
                    pairs.append((i, j))
                    continue
        if j > start[i]:
            cost = _insert_cost(ref[i - 1].w if i else None, heard[j - 1].w)
            if here == rows[i][j - 1 - start[i]] + cost:
                j -= 1
                pairs.append((None, j))
                continue
        i -= 1
        pairs.append((i, None))
    return pairs[::-1]


def _dress(word: str, like: str) -> str:
    """Từ mới mang khoảng trắng, dấu câu và chữ hoa đầu của từ Whisper nó thay."""
    before, core, after = _strip(like)
    if core[:1].isupper():
        word = word[:1].upper() + word[1:]
    return f"{before}{word}{after}"


def _choose(
    ref: Sequence[RawWord], heard: Sequence[RawWord], pairs: Sequence[_Pair]
) -> dict[int, list[str]]:
    """Từ Whisper thứ i được thay bằng danh sách từ nào. Từ không có trong kết quả: giữ nguyên."""
    changes: dict[int, list[str]] = {}
    dropped: list[int] = []

    def flush() -> None:
        if len(dropped) <= MAX_DROP:
            changes.update((i, []) for i in dropped)
        dropped.clear()

    leading: list[int] = []  # từ nghe thêm trước từ Whisper đầu tiên
    last: int | None = None
    for i, j in pairs:
        if i is not None and j is None:
            last = i
            if _protected(ref[i].w) or (ref[i].p or 0.0) >= KEEP_PROBABILITY:
                flush()
            else:
                dropped.append(i)
            continue
        flush()
        if j is None:
            continue
        word = _strip(heard[j].w)[1]
        valid = _is_syllable(word)
        if i is None:
            if last is None:
                leading.append(j)
            elif (
                valid
                and not _protected(ref[last].w)
                and changes.get(last) != []
                and abs(heard[j].s - ref[last].e) <= MAX_SHIFT_SEC
            ):
                changes.setdefault(last, [ref[last].w]).append(f" {word}")
            continue
        last = i
        if valid and _key(ref[i].w) != _key(word) and not _protected(ref[i].w):
            changes[i] = [_dress(word, ref[i].w)]
    flush()

    near = [
        j
        for j in leading
        if ref[0].s - heard[j].s <= MAX_SHIFT_SEC and _is_syllable(_strip(heard[j].w)[1])
    ]
    if near and changes.get(0) != [] and not _protected(ref[0].w):
        first = changes.get(0, [ref[0].w])
        changes[0] = [f" {_strip(heard[j].w)[1]}" for j in near] + first
    return changes


def _rebuild(segment: RawSegment, changes: dict[int, list[str]], offset: int) -> RawSegment:
    """Segment với các từ đã thay. Từ chèn thêm chia nhau thời gian từ đầu từ đứng cạnh
    tới từ kế tiếp."""
    words: list[RawWord] = []
    for k, old in enumerate(segment.words):
        new = changes.get(offset + k)
        if new is None:
            words.append(old)
            continue
        if not new:
            _, _, after = _strip(old.w)
            if after and words and not _strip(words[-1].w)[2]:
                words[-1] = replace(words[-1], w=words[-1].w + after)
            continue
        if len(new) > 1:
            new = _move_punctuation(new)
        end = old.e
        if len(new) > 1:
            following = segment.words[k + 1].s if k + 1 < len(segment.words) else segment.end
            end = max(end, following)
        step = (end - old.s) / len(new)
        for n, w in enumerate(new):
            words.append(RawWord(w=w, s=old.s + n * step, e=old.s + (n + 1) * step, p=old.p))
        words[-1] = replace(words[-1], e=end)

    _capitalize(words, segment.words[0].w)
    return replace(segment, text="".join(w.w for w in words).strip(), words=tuple(words))


def _move_punctuation(words: list[str]) -> list[str]:
    """Dấu câu theo sau từ Whisper phải đứng sau từ cuối cùng của nhóm thay cho nó."""
    words = list(words)
    for n, w in enumerate(words[:-1]):
        before, core, after = _strip(w)
        if after:
            words[n] = before + core
            words[-1] += after
    return words


def _capitalize(words: list[RawWord], original_first: str) -> None:
    """Đầu câu viết hoa, kể cả khi từ đầu câu của Whisper đã bị bỏ hoặc có từ chèn trước nó."""
    starts = _strip(original_first)[1][:1].isupper()
    for n, w in enumerate(words):
        before, core, after = _strip(w.w)
        if starts and core:
            words[n] = replace(w, w=before + core[:1].upper() + core[1:] + after)
        if core:
            starts = after.rstrip("\"'”’)").endswith(_SENTENCE_END)


def fuse(segments: Sequence[RawSegment], heard: Sequence[RawWord]) -> list[RawSegment]:
    """Kết quả Whisper với các từ tiếng Việt đã sửa theo model thứ hai."""
    ref = [w for s in segments for w in s.words]
    heard = [w for w in heard if _key(w.w)]
    if not ref or not heard:
        return list(segments)

    # Từ chỉ có dấu câu không tham gia căn; giữ nguyên tại chỗ.
    spoken = [k for k, w in enumerate(ref) if _key(w.w)]
    if not spoken:
        return list(segments)
    words = [ref[k] for k in spoken]
    chosen = _choose(words, heard, _align(words, heard))
    changes = {spoken[i]: new for i, new in chosen.items() if new != [words[i].w]}

    result, offset = [], 0
    for seg in segments:
        count = len(seg.words)
        touched = any(offset + k in changes for k in range(count))
        result.append(_rebuild(seg, changes, offset) if touched else seg)
        offset += count
    return result
