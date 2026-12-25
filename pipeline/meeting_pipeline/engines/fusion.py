"""Ghép hai bản nhận dạng của cùng một audio thành một transcript, từng từ một.

`fuse()` nhận kết quả Whisper (có dấu câu, chữ hoa, chữ số) và danh sách từ của model thứ hai
(Gipformer: chỉ có từ tiếng Việt viết thường). Whisper là khung: segment, mốc thời gian, dấu câu
và chữ hoa luôn của Whisper. Chỗ hai bản khác nhau:

- Từ của Whisper có chữ số hoặc không phải âm tiết tiếng Việt (tên nước ngoài): giữ Whisper.
- Còn lại lấy từ của model thứ hai, trừ khi đó không phải âm tiết tiếng Việt.
- Model thứ hai không nghe thấy từ của Whisper: chỉ bỏ khi Whisper cũng không chắc
  (`KEEP_PROBABILITY`) và không quá `MAX_DROP` từ liền nhau.
- Từ model thứ hai nghe thêm được chèn cạnh một từ của Whisper cách không quá `MAX_SHIFT_SEC`.
- Quãng Whisper bỏ hẳn, không sinh chữ nào: lời model thứ hai nghe được ở đó thành segment riêng,
  đúng thời điểm nó được nói, nếu model đủ chắc.
- Segment Whisper bịa trên tiếng ồn ("Hãy subscribe cho kênh…"): thay trọn bằng lời model thứ
  hai nghe được trong khoảng đó, nếu nó đủ chắc.

Segment của Whisper không đổi từ nào thì trả nguyên. Hàm thuần, deterministic, không gọi model.
"""

from __future__ import annotations

import functools
import math
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from meeting_pipeline.stages.asr_post import (
    RawSegment,
    RawWord,
    filter_hallucinations,
    normalize_segment,
)

# Hai model lệch mốc thời gian vài trăm ms; xa hơn mức này thì không thể là cùng một từ.
MAX_SHIFT_SEC = 3.0
# Số từ liền nhau tối đa của Whisper được bỏ khi model thứ hai không nghe thấy.
MAX_DROP = 2
# Whisper chắc từ mức này trở lên thì không bỏ từ, kể cả khi model thứ hai không nghe thấy.
KEEP_PROBABILITY = 0.9
# Khoảng nghỉ đủ để coi từ nghe thêm là lời nói mới, không thuộc câu trước.
PAUSE_SEC = 0.3
MIN_WORD_SEC = 0.15
# Lời nghe được ở chỗ Whisper bịa hoặc bỏ hẳn chỉ dùng khi có đủ từ và model thứ hai đủ chắc.
MIN_RECOVERED_WORDS = 3
MIN_RECOVERED_PROBABILITY = 0.6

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
_CLOSING = "\"'”’)"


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
    từ giống hệt ở chỗ khác. `start[i]` là cột đầu tiên được tính ở hàng i. Hàng i với tới từ
    kế tiếp của Whisper, để lời nằm giữa một khoảng trống dài đứng trước từ đó, không đứng sau.
    """
    n, m = len(ref), len(heard)
    times = [w.s for w in heard]
    ref_keys, heard_keys = [_key(w.w) for w in ref], [_key(w.w) for w in heard]

    def reach(i: int) -> int:
        return bisect_right(times, ref[i].s + MAX_SHIFT_SEC) if i < n else m

    end = reach(0)
    start = [0]
    rows = [[float(j) for j in range(end + 1)]]
    for i in range(1, n + 1):
        word = ref[i - 1]
        lo = min(max(bisect_left(times, word.s - MAX_SHIFT_SEC), start[-1]), end)
        hi = max(end, reach(i))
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


@dataclass
class _Change:
    """Một từ Whisper sau khi ghép: chữ mới (rỗng là bỏ) và các từ nghe thêm quanh nó."""

    word: str
    before: list[RawWord] = field(default_factory=list)
    after: list[RawWord] = field(default_factory=list)


def _choose(
    ref: Sequence[RawWord],
    heard: Sequence[RawWord],
    pairs: Sequence[_Pair],
    boundaries: set[int],
) -> tuple[dict[int, _Change], dict[int, list[RawWord]]]:
    """Thay đổi của từ Whisper thứ i, và lời ở quãng Whisper bỏ hẳn ngay trước từ thứ i.

    Từ của Whisper không có trong kết quả thứ nhất: giữ nguyên. `boundaries` là các vị trí có
    thể thêm segment mới; quãng bỏ sót ở giữa một segment thì chèn thẳng vào segment đó.
    """
    changes: dict[int, _Change] = {}
    dropped: list[int] = []

    def flush() -> None:
        if len(dropped) <= MAX_DROP:
            changes.update((i, _Change("")) for i in dropped)
        dropped.clear()

    extra: dict[int, list[RawWord]] = {}  # từ nghe thêm ngay trước từ Whisper thứ i
    following = 0
    for i, j in pairs:
        if i is not None:
            following = i + 1
            if j is None:
                if _protected(ref[i].w) or (ref[i].p or 0.0) >= KEEP_PROBABILITY:
                    flush()
                else:
                    dropped.append(i)
                continue
        flush()
        if j is None:
            continue
        word = _strip(heard[j].w)[1]
        if not _is_syllable(word):
            continue
        if i is None:
            extra.setdefault(following, []).append(replace(heard[j], w=f" {word}"))
        elif _key(ref[i].w) != _key(word) and not _protected(ref[i].w):
            changes[i] = _Change(_dress(word, ref[i].w))
    flush()

    skipped: dict[int, list[RawWord]] = {}
    for i, words in extra.items():
        near_previous = i > 0 and words[-1].s - ref[i - 1].e <= MAX_SHIFT_SEC
        near_next = i < len(ref) and ref[i].s - words[0].s <= MAX_SHIFT_SEC
        if near_previous or near_next:
            host = i - 1 if near_previous else i
            change = changes.get(host) or _Change(ref[host].w)
            if change.word and not _protected(ref[host].w):
                (change.after if near_previous else change.before).extend(words)
                changes[host] = change
        elif _is_sure(words):
            if i in boundaries:
                skipped[i] = words
            else:
                change = changes.setdefault(i - 1, _Change(ref[i - 1].w))
                change.word = change.word or ref[i - 1].w
                change.after.extend(words)
    return changes, skipped


def _spread(words: Sequence[str], start: float, end: float, p: float | None) -> list[RawWord]:
    """Chia đều khoảng thời gian cho các từ."""
    step = (end - start) / len(words)
    return [
        RawWord(w=w, s=start + n * step, e=start + (n + 1) * step, p=p) for n, w in enumerate(words)
    ]


def _place(old: RawWord, change: _Change, floor: float, limit: float) -> list[RawWord]:
    """Từ mới kèm mốc thời gian, nằm giữa hai từ kề bên (`floor` tới `limit`).

    Từ nghe thêm nằm trong khoảng lặng phía trước hoặc phía sau nếu đủ chỗ, không thì chia thời
    gian với từ `old`. Dấu câu ở lại với `old` khi có quãng nghỉ. Không có quãng nghỉ thì
    dấu kết câu chuyển ra sau từ cuối cùng, dấu phẩy bỏ đi vì không còn đúng chỗ.
    """
    opening: list[RawWord] = []
    host = [change.word]
    if change.before:
        words = [w.w for w in change.before]
        start = max(change.before[0].s, floor)
        if old.s - start >= MIN_WORD_SEC * len(words):
            opening = _spread(words, start, old.s, old.p)
        else:
            host = words + host
    return opening + _place_after(old, host, change.after, limit)


def _place_after(
    old: RawWord, host: list[str], heard: Sequence[RawWord], limit: float
) -> list[RawWord]:
    """`host` ở chỗ của từ `old`, theo sau là các từ nghe thêm."""
    extra = [w.w for w in heard]
    if not extra:
        return [replace(old, w=host[0])] if len(host) == 1 else _spread(host, old.s, old.e, old.p)
    need = MIN_WORD_SEC * len(extra)
    if heard[0].s - old.e < PAUSE_SEC:
        before, core, after = _strip(host[-1])
        host[-1] = before + core
        if after.rstrip(_CLOSING).endswith(_SENTENCE_END):
            extra[-1] += after
    if limit - old.e < need:
        return _spread(host + extra, old.s, max(old.e, limit), old.p)
    start = min(max(old.e, heard[0].s), limit - need)
    end = min(max(heard[-1].e, start + need), limit)
    return _spread(host, old.s, old.e, old.p) + _spread(extra, start, end, old.p)


def _rebuild(
    segment: RawSegment, changes: dict[int, _Change], offset: int, previous: float, following: float
) -> RawSegment:
    """Segment với các từ đã thay, nằm giữa cuối segment trước và đầu segment kế tiếp."""
    words: list[RawWord] = []
    for k, old in enumerate(segment.words):
        change = changes.get(offset + k)
        if change is None:
            words.append(old)
        elif change.word:
            floor = words[-1].e if words else previous
            limit = segment.words[k + 1].s if k + 1 < len(segment.words) else following
            words += _place(old, change, floor, limit)
        elif words and not _strip(words[-1].w)[2]:
            # Từ bị bỏ để lại dấu câu cho từ đứng trước.
            words[-1] = replace(words[-1], w=words[-1].w + _strip(old.w)[2])

    _capitalize(words, segment.words[0].w)
    return replace(
        segment,
        start=min([segment.start, *(w.s for w in words[:1])]),
        end=max([segment.end, *(w.e for w in words[-1:])]),
        text="".join(w.w for w in words).strip(),
        words=tuple(words),
    )


def _capitalize(words: list[RawWord], original_first: str) -> None:
    """Đầu câu viết hoa, kể cả khi từ đầu câu của Whisper đã bị bỏ hoặc có từ chèn trước nó."""
    starts = _strip(original_first)[1][:1].isupper()
    for n, w in enumerate(words):
        before, core, after = _strip(w.w)
        if starts and core:
            words[n] = replace(w, w=before + core[:1].upper() + core[1:] + after)
        if core:
            starts = after.rstrip(_CLOSING).endswith(_SENTENCE_END)


def _is_fabricated(segment: RawSegment) -> bool:
    """Whisper bịa ra segment này: bộ lọc của stage asr sẽ bỏ nó."""
    clean = normalize_segment(segment, max(segment.end, segment.start) + 1.0)
    return clean is not None and not filter_hallucinations([clean])[0]


def _is_sure(words: Sequence[RawWord]) -> bool:
    """Model thứ hai nghe được đủ từ và đủ chắc để dùng khi không có Whisper đối chiếu."""
    if len(words) < MIN_RECOVERED_WORDS:
        return False
    return sum(w.p or 0.0 for w in words) / len(words) >= MIN_RECOVERED_PROBABILITY


def _speech(words: Sequence[RawWord], start: float, end: float) -> list[RawSegment]:
    """Segment chỉ có lời của model thứ hai, trong khoảng `start` tới `end`, tách ở quãng nghỉ.

    Không có điểm số của Whisper: chúng nói về câu Whisper bịa hoặc không nghe thấy.
    """
    parts: list[list[RawWord]] = []
    for w in words:
        w = replace(w, s=min(max(w.s, start), end), e=min(max(w.e, w.s, start), end))
        if parts and w.s - parts[-1][-1].e < PAUSE_SEC:
            parts[-1].append(w)
        else:
            parts.append([replace(w, w=w.w.title())])
    return [
        RawSegment(
            start=part[0].s,
            end=part[-1].e,
            text="".join(w.w for w in part).strip(),
            words=tuple(part),
        )
        for part in parts
    ]


def fuse(segments: Sequence[RawSegment], heard: Sequence[RawWord]) -> list[RawSegment]:
    """Kết quả Whisper với các từ tiếng Việt đã sửa và lời bỏ sót đã thêm theo model thứ hai."""
    fabricated = [_is_fabricated(s) for s in segments]
    # Segment bịa hoặc không có mốc từng từ không tham gia căn; lời nghe được trong đó để riêng.
    apart = [n for n, s in enumerate(segments) if fabricated[n] or not s.words]
    inside: dict[int, list[RawWord]] = {n: [] for n in apart}
    outside: list[RawWord] = []
    for w in heard:
        if not _key(w.w):
            continue
        middle = (w.s + w.e) / 2
        host = next((n for n in apart if segments[n].start <= middle <= segments[n].end), None)
        (outside if host is None else inside[host]).append(w)

    merged = _fuse_words([s for n, s in enumerate(segments) if n not in inside], outside)
    for n in apart:
        words = [w for w in inside[n] if _is_syllable(_strip(w.w)[1])]
        if fabricated[n] and _is_sure(words):
            merged += _speech(words, segments[n].start, segments[n].end)
        else:
            # Segment bịa mà model thứ hai không chắc: để bộ lọc bỏ như khi không ghép.
            merged.append(segments[n])
    return sorted(merged, key=lambda s: s.start)


def _fuse_words(segments: Sequence[RawSegment], heard: Sequence[RawWord]) -> list[RawSegment]:
    if not heard:
        return list(segments)
    # Từ chỉ có dấu câu không tham gia căn; giữ nguyên tại chỗ.
    ref = [(n, w) for n, s in enumerate(segments) for w in s.words]
    spoken = [k for k, (_, w) in enumerate(ref) if _key(w.w)]
    owner = [ref[k][0] for k in spoken] + [len(segments)]
    words = [ref[k][1] for k in spoken]
    boundaries = {i for i in range(len(owner)) if i == 0 or owner[i] != owner[i - 1]}
    chosen, skipped = _choose(words, heard, _align(words, heard), boundaries)
    changes = {spoken[i]: change for i, change in chosen.items()}
    added = {
        owner[i]: _speech(
            missed,
            words[i - 1].e if i > 0 else -math.inf,
            words[i].s if i < len(words) else math.inf,
        )
        for i, missed in skipped.items()
    }

    result: list[RawSegment] = []
    offset = 0
    for n, seg in enumerate(segments):
        result += added.get(n, [])
        count = len(seg.words)
        if any(offset + k in changes for k in range(count)):
            previous = result[-1].end if result else 0.0
            following = min((s.start for s in segments[n + 1 :][:1]), default=math.inf)
            result.append(_rebuild(seg, changes, offset, previous, max(following, seg.end)))
        else:
            result.append(seg)
        offset += count
    return result + added.get(len(segments), [])
