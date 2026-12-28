"""Kiểm phép tính ngoài phân số: số tự nhiên, số thập phân, số đo đại lượng, tỉ số phần trăm (§11.2.5).

Đọc được "25 × 4 = 100", "(5 + 3) × 2 = 16 (cm)", "3 m 5 cm = 305 cm", "17 : 5 = 3 dư 2", "4,5 > 4,45" và lời nói
"hai mươi lăm nhân bốn bằng một trăm". Không chắc cách hiểu thì bỏ qua: thà để giáo viên đọc còn hơn báo sai oan.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

MAX_VALUE = 10**12
MAX_TOKENS = 60

# đơn vị → (đại lượng, số mũ, hệ số so với đơn vị gốc)
_UNITS: dict[str, tuple[str, int, Fraction]] = {}
for _name, _k in {"mm": "0.001", "cm": "0.01", "dm": "0.1", "m": "1", "dam": "10", "hm": "100", "km": "1000"}.items():
    _UNITS[_name] = ("dài", 1, Fraction(_k))
    for _power, _marks in ((2, ("²", "2", " vuông")), (3, ("³", "3", " khối"))):
        for _mark in _marks:
            _UNITS[_name + _mark] = ("dài", _power, Fraction(_k) ** _power)
_UNITS["ha"] = ("dài", 2, Fraction(10_000))
_UNITS |= {u: ("dài", 3, Fraction(k)) for u, k in {"ml": "0.000001", "l": "0.001", "lít": "0.001"}.items()}
_UNITS |= {
    u: ("nặng", 1, Fraction(k))
    for u, k in {"g": 1, "dag": 10, "hg": 100, "kg": 1000, "yến": 10_000, "tạ": 100_000, "tấn": 1_000_000}.items()
}
_UNITS |= {
    u: ("giờ", 1, Fraction(k)) for u, k in {"giây": 1, "phút": 60, "giờ": 3600, "ngày": 86_400, "tuần": 604_800}.items()
}
_UNITS |= {u: ("năm", 1, Fraction(k)) for u, k in {"tháng": 1, "năm": 12, "thế kỉ": 1200, "thế kỷ": 1200}.items()}
_UNITS["đồng"] = ("tiền", 1, Fraction(1))
_UNITS |= {
    f"{far}/{per}": ("tốc độ", 1, _UNITS[far][2] / _UNITS[time][2])
    for far in ("m", "km")
    for per, time in {"giờ": "giờ", "h": "giờ", "phút": "phút", "giây": "giây", "s": "giây"}.items()
}
_SPELLED = {
    "xăng-ti-mét": "cm", "xăng ti mét": "cm", "đề-xi-mét": "dm", "đề xi mét": "dm", "mi-li-mét": "mm", "mi li mét": "mm",
    "ki-lô-mét": "km", "ki lô mét": "km", "mét": "m", "ki-lô-gam": "kg", "ki lô gam": "kg", "gam": "g", "héc-ta": "ha",
    "héc ta": "ha", "mi-li-lít": "ml", "mi li lít": "ml",
}  # fmt: skip

_RELATIONS = {
    "lớn hơn hoặc bằng": "≥", "bé hơn hoặc bằng": "≤", "lớn hơn": ">", "nhiều hơn": ">", "dài hơn": ">", "nặng hơn": ">",
    "bé hơn": "<", "nhỏ hơn": "<", "ít hơn": "<", "ngắn hơn": "<", "nhẹ hơn": "<", "bằng": "=",
    "là": "~=", "được": "~=",  # dấu ~: chữ này còn nhiều nghĩa khác
}  # fmt: skip
_OPERATIONS = {"cộng": "+", "trừ": "-", "nhân": "*", "chia": ":"}
_DIGITS = {
    "không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6, "bảy": 7,
    "bẩy": 7, "tám": 8, "chín": 9,
}  # fmt: skip
_SCALES = {"nghìn": 1_000, "ngàn": 1_000, "triệu": 1_000_000, "tỉ": 1_000_000_000, "tỷ": 1_000_000_000}
_SMALL = {"mười": 10, "mươi": 10, "trăm": 100}
_NUMBER_WORDS = {*_DIGITS, *_SCALES, *_SMALL, "linh", "lẻ"}


@dataclass(frozen=True)
class Statement:
    """Một đẳng thức hay bất đẳng thức đọc được trọn vẹn."""

    text: str  # dạng chuẩn, để so hai câu có nói cùng một phép tính không
    truth: bool
    sides: tuple[Fraction, ...]
    span: tuple[int, int]
    denied: bool = False  # "25 × 4 không bằng 90"


@dataclass(frozen=True)
class _Token:
    kind: str  # num | unit | op | rel | open | close | rem | not | stop
    value: object
    start: int
    end: int


@dataclass(frozen=True)
class _Quantity:
    value: Fraction  # đã đổi về đơn vị gốc
    shown: Fraction  # con số người viết ghi ra
    dim: tuple[str, int] | None = None


class _Unreadable(Exception):
    pass


def _alternatives(words) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


_BOUND = r"(?![\w²³])"
_TOKEN = re.compile(
    rf"(?P<note>\(\s*(?:{_alternatives([*_UNITS, *_SPELLED])})\s*\))"
    # "12 345", "12.345", "4,5". Dấu phẩy có khoảng trắng phía sau là dấu liệt kê
    r"|(?P<num>\d{1,3}(?:[. \u00a0]\d{3})+(?:,\d+)?(?![\d])|\d+(?:,\d+)?)"
    rf"|(?P<rel>(?:{_alternatives(_RELATIONS)}){_BOUND}|[=<>≤≥])"
    rf"|(?P<opw>(?:{_alternatives(_OPERATIONS)}){_BOUND})"
    rf"|(?P<unit>(?:{_alternatives([*_UNITS, *_SPELLED])}){_BOUND})"
    rf"|(?P<not>(?:không|chẳng|chưa)(?:\s+(?:phải|thể))?(?=\s+(?:{_alternatives(_RELATIONS)}){_BOUND}))"
    rf"|(?P<word>(?:{_alternatives(_NUMBER_WORDS)}){_BOUND})"
    rf"|(?P<comma>phẩy{_BOUND})"
    rf"|(?P<rem>dư{_BOUND})"
    r"|(?P<op>[+\-*:/%])|(?P<open>\()|(?P<close>\))|(?P<space>\s+)"
    r"|(?P<skip>(?:thì|sẽ|cũng|ra|kết quả|có)" + _BOUND + r")|(?P<stop>[^\W\d_]+|.)",
    re.S,
)  # fmt: skip


_NOT_CLAIMED = re.compile(r"\bhơn\b(?=[^.?!;]*\b(?:bao nhiêu|mấy)\b)|\bbằng\b(?=\s+\w+\s+cách\b)")


def statements(text: str) -> list[Statement]:
    """Mọi đẳng thức, bất đẳng thức đọc được trong `text`. Vị trí tính trên `text` đã chuẩn NFC."""
    text = unicodedata.normalize("NFC", text)
    flat = text.lower()
    for a, b in (("×", "*"), ("÷", ":"), ("−", "-"), ("–", "-"), ("·", "*")):
        flat = flat.replace(a, b)
    flat = re.sub(r"(?<=[\d)] )x(?= [\d(])|(?<=\d)x(?=\d)", "*", flat)
    # "nặng hơn 1 kg bao nhiêu lần", "bằng hai cách": không khẳng định gì về số đứng sau
    flat = _NOT_CLAIMED.sub(lambda m: ";" * len(m.group()), flat)
    out: list[Statement] = []
    chunk: list[_Token] = []
    for token in [*_tokens(flat), _Token("stop", "", len(flat), len(flat))]:
        if token.kind != "stop":
            chunk.append(token)
            continue
        if chunk:
            out += _read(chunk, flat[: chunk[0].start])
        chunk = []
    return out


def _tokens(flat: str) -> list[_Token]:
    out: list[_Token] = []
    words: list[tuple[str, int, int]] = []

    def flush() -> None:
        if not words:
            return
        value = _spoken([w for w, _, _ in words])
        out.append(_Token("stop" if value is None else "num", value, words[0][1], words[-1][2]))
        words.clear()

    for m in _TOKEN.finditer(flat):
        kind, said, at = m.lastgroup, m.group(), m.span()
        if kind == "space":
            continue
        # "năm" là số 5 hay đơn vị thời gian: đứng sau một con số viết bằng chữ số thì là đơn vị
        if kind == "unit" and said in _NUMBER_WORDS and not (out and out[-1].kind == "num" and not words):
            kind = "word"
        if kind == "word":
            words.append((said, *at))
            continue
        if kind == "comma" and words:
            words.append((",", *at))
            continue
        flush()
        if kind == "num":
            out.append(_Token("num", _figure(said), *at))
        elif kind in ("unit", "note"):
            name = said.strip("() ")
            out.append(_Token(kind, _SPELLED.get(name, name), *at))
        elif kind == "rel":
            out.append(_Token("rel", _RELATIONS.get(said, said), *at))
        elif said == ":" and (not out or out[-1].kind == "stop"):
            out.append(_Token("stop", said, *at))  # "Ví dụ: 5 + 3 = 8"
        elif kind in ("op", "opw"):
            out.append(_Token("op", _OPERATIONS.get(said, said), *at))
        elif kind == "skip":
            continue
        else:
            out.append(_Token("stop" if kind == "comma" else kind, said, *at))
    flush()
    return out


def _figure(said: str) -> Fraction:
    whole, _, part = said.partition(",")
    whole = re.sub(r"[. \u00a0]", "", whole)
    return Fraction(f"{whole}.{part}" if part else whole)


def _spoken(words: list[str]) -> Fraction | None:
    if "," in words:
        at = words.index(",")
        whole, part = _whole(words[:at]), words[at + 1 :]
        if whole is None or not part:
            return None
        if all(w in _DIGITS for w in part):
            return Fraction(f"{whole}.{''.join(str(_DIGITS[w]) for w in part)}")
        tail = _whole(part)
        return None if tail is None else Fraction(f"{whole}.{tail}")
    value = _whole(words)
    return None if value is None else Fraction(value)


def _whole(words: list[str]) -> int | None:
    """ "một nghìn hai trăm linh năm" → 1205. Hai số đọc liền nhau thì không đoán."""
    total, group, last_scale = 0, [], 10**12
    for w in words:
        if w in _SCALES:
            size = _under_thousand(group)
            if size is None or _SCALES[w] >= last_scale:
                return None
            total, group, last_scale = total + size * _SCALES[w], [], _SCALES[w]
        else:
            group.append(w)
    if not group:
        return total if words else None
    rest = _under_thousand(group)
    return None if rest is None else total + rest


def _under_thousand(words: list[str]) -> int | None:
    text = " ".join(words)
    d = _alternatives(_DIGITS)
    m = re.fullmatch(rf"(?:({d}) trăm)?(?: ?(?:linh|lẻ) ({d})| ?({d}) mươi(?: ({d}))?| ?mười(?: ({d}))?| ?({d}))?", text)
    if not text or m is None:
        return None
    hundreds, odd, tens, ones, teen, single = m.groups()
    if hundreds and single:
        return None  # "hai trăm ba": người nói thường muốn nói 230
    value = 100 * _DIGITS[hundreds] if hundreds else 0
    if tens:
        value += 10 * _DIGITS[tens]
    elif "mười" in words:
        value += 10
    return value + sum(_DIGITS[w] for w in (odd, ones, teen, single) if w)


def _read(tokens: list[_Token], before: str) -> list[Statement]:
    """Một đoạn liền mạch: vế, dấu, vế, dấu, vế… `before`: chữ đứng ngay trước đoạn này."""
    if len(tokens) > MAX_TOKENS or not any(t.kind == "rel" for t in tokens):
        return []
    parts: list[list[_Token]] = [[]]
    rels: list[tuple[str, bool]] = []
    negated = False
    for t in tokens:
        if t.kind == "not":
            negated = True
        elif t.kind == "rel":
            rels.append((str(t.value), negated))
            parts.append([])
            negated = False
        else:
            parts[-1].append(t)
    parts = [_balanced(p) for p in parts]
    out = []
    for i, ((left, right), (rel, denied)) in enumerate(zip(pairwise(parts), rels, strict=True)):
        if not left or not right or (i == 0 and not _stands_alone(left, before)):
            continue
        verdict = _verdict(left, rel, right)
        if not (verdict and verdict[0]) and (after := _after_label(left)):
            # "Tách số 3507: 3507 = 3000 + 500 + 7": dấu hai chấm của câu văn, không phải phép chia
            if (other := _verdict(after, rel, right)) and _shape(after) != _shape(right):
                left, verdict = after, other
        if verdict is None:
            continue
        truth, sides = verdict
        if rel == "~=" and i + 1 < len(rels) and rels[i + 1][0] == "~=" and not parts[i + 2]:
            continue  # "5 × 3 là 5 được lấy 3 lần": sau chữ "là" là một câu chữ, không phải kết quả
        if rel.startswith("~") and not (_computes(left) or left[-1].kind == "unit"):
            continue  # "chữ số hàng chục là 4": chữ "là" chỉ thay dấu bằng sau một phép tính hay số đo
        if rel.startswith("~") and not _computes(left) and left[-1].value == right[-1].value:
            continue  # "chu vi tam giác có các cạnh 4 cm, 5 cm, 8 cm là 17 cm": số đo cuối không phải cả vế trái
        shown = f"{_shape(left)} {rel.lstrip('~')} {_shape(right)}"
        out.append(Statement(shown, truth, sides, (left[0].start, right[-1].end), denied))
    return out


def _verdict(left: list[_Token], rel: str, right: list[_Token]) -> tuple[bool, tuple[Fraction, ...]] | None:
    try:
        return _judge(left, rel.lstrip("~"), right)
    except (_Unreadable, ZeroDivisionError):
        return None


def _after_label(part: list[_Token]) -> list[_Token]:
    """Phần sau dấu hai chấm viết liền chữ trước, cách chữ sau ("Số 3507: …"). "72 : 8" và "72:8" vẫn là phép chia."""
    for i in range(len(part) - 2, 0, -1):
        if part[i].value == ":" and part[i - 1].end == part[i].start and part[i].end < part[i + 1].start:
            return part[i + 1 :]
    return []


def _balanced(part: list[_Token]) -> list[_Token]:
    """Bỏ ngoặc của câu văn: "(vì 5 > 3)"."""
    extra = sum(t.kind == "open" for t in part) - sum(t.kind == "close" for t in part)
    while extra > 0 and part and part[0].kind == "open":
        part, extra = part[1:], extra - 1
    while extra < 0 and part and part[-1].kind == "close":
        part, extra = part[:-1], extra + 1
    return part


def _computes(part: list[_Token]) -> bool:
    return any(t.kind == "op" and t.value not in "/%" for t in part)


# Con số đứng một mình sau chữ khác thường là phần cuối của một cụm: "trung bình cộng của 4 và 6 bằng 5"
_OPENERS = set("vì nên thì rằng là bơ nghĩ bảo nói thấy vậy ơ nha nè ta mình tớ mà nhưng do rồi à ừ dụ nhớ biết tức".split())
_OPENERS |= {"đổi", "điền", "viết", "ghi"}
_RESULT_OF = ("kết quả của", "giá trị của", "tổng của", "hiệu của", "tích của", "thương của", "giá trị biểu thức của")


def _stands_alone(left: list[_Token], before: str) -> bool:
    said = re.findall(r"[^\W\d_]+|[^\w\s]", before)[-1:]
    if not said or not said[0].isalpha():
        return True
    if _computes(left):
        return said[0] != "của" or before.rstrip().endswith(_RESULT_OF)
    return said[0] in _OPENERS


def _shape(part: list[_Token]) -> str:
    return " ".join(_written(t.value) if t.kind == "num" else str(t.value) for t in part if t.kind != "note")


def _written(value: Fraction) -> str:
    """0,75 chứ không phải 3/4: con số đọc được luôn là số tự nhiên hoặc số thập phân hữu hạn."""
    if value.denominator == 1:
        return str(value.numerator)
    places = next(n for n in range(1, 40) if (value * 10**n).denominator == 1)
    whole, part = divmod(int(value * 10**places), 10**places)
    return f"{whole},{part:0{places}d}"


def _judge(left: list[_Token], rel: str, right: list[_Token]) -> tuple[bool, tuple[Fraction, ...]]:
    if at := next((i for i, t in enumerate(right) if t.kind == "rem"), None):
        return _with_rest(left, rel, right, at)
    a, b = _value(left), _value(right)
    if a.dim != b.dim:
        if a.dim and b.dim:
            if a.dim[0] == b.dim[0] and rel == "=" and _computes(left):
                return False, (a.value, b.value)  # 5 cm × 3 cm = 15 cm
            raise _Unreadable
        if rel != "=" or not _computes(right if a.dim else left):
            raise _Unreadable
        x, y = a.shown, b.shown  # "(5 + 3) × 2 = 16 cm"
    else:
        x, y = a.value, b.value
    truth = {"=": x == y, "<": x < y, ">": x > y, "≤": x <= y, "≥": x >= y}[rel]
    if not truth and rel == "=" and _computes(right) and right[0].value == a.shown:
        raise _Unreadable  # nói liền hai bước: "5 cộng 3 bằng 8 nhân 2 bằng 16"
    return truth, (x, y)


def _with_rest(left: list[_Token], rel: str, right: list[_Token], at: int) -> tuple[bool, tuple[Fraction, ...]]:
    """ "17 : 5 = 3 dư 2", "17 : 5 = 3 (dư 2)"."""
    kinds = [t.kind for t in right if t.kind not in ("open", "close", "note")]
    numbers = [t.value for t in (*left, *right) if t.kind == "num"]
    if (
        [t.kind for t in left] != ["num", "op", "num"]
        or left[1].value != ":"
        or kinds != ["num", "rem", "num"]
        or rel != "="
    ):
        raise _Unreadable
    whole, by, times, rest = numbers
    return whole == by * times + rest and 0 <= rest < by, (whole / by, times, rest)


class _Parser:
    def __init__(self, tokens: list[_Token]) -> None:
        self.tokens, self.at = tokens, 0

    def peek(self, kind: str, *values: str) -> _Token | None:
        t = self.tokens[self.at] if self.at < len(self.tokens) else None
        return t if t and t.kind == kind and (not values or t.value in values) else None

    def take(self, kind: str, *values: str) -> _Token | None:
        t = self.peek(kind, *values)
        self.at += t is not None
        return t

    def sum(self) -> _Quantity:
        left = self.product()
        while op := self.take("op", "+", "-"):
            right = self.product()
            if left.dim != right.dim:
                raise _Unreadable
            sign = 1 if op.value == "+" else -1
            left = _Quantity(left.value + sign * right.value, left.shown + sign * right.shown, left.dim)
        return left

    def product(self) -> _Quantity:
        left = self.atom()
        while op := self.take("op", "*", ":"):
            right = self.atom()
            if op.value == "*":
                left = _Quantity(left.value * right.value, left.shown * right.shown, _times(left.dim, right.dim, 1))
            else:
                left = _Quantity(left.value / right.value, left.shown / right.shown, _times(left.dim, right.dim, -1))
        return left

    def atom(self) -> _Quantity:
        if self.take("open"):
            inner = self.sum()
            if not self.take("close"):
                raise _Unreadable
            return inner
        number = self.number()
        if self.take("op", "%"):
            return _Quantity(number / 100, number / 100)
        unit = self.take("unit")
        if unit is None:
            return _Quantity(number, number)
        what, power, factor = _UNITS[unit.value]
        total, shown = number * factor, number
        while (nxt := self.peek("num")) and self.at + 1 < len(self.tokens) and self.tokens[self.at + 1].kind == "unit":
            smaller = _UNITS[self.tokens[self.at + 1].value]  # "3 m 5 cm"
            if smaller[:2] != (what, power) or smaller[2] >= factor:
                raise _Unreadable
            total, factor = total + nxt.value * smaller[2], smaller[2]
            shown = total / factor
            self.at += 2
        return _Quantity(total, shown, (what, power))

    def number(self) -> Fraction:
        top = self.take("num")
        if top is None or top.value >= MAX_VALUE:
            raise _Unreadable
        if not self.take("op", "/"):
            return top.value
        bottom = self.take("num")
        if bottom is None:
            raise _Unreadable
        return top.value / bottom.value


def _times(a: tuple[str, int] | None, b: tuple[str, int] | None, sign: int) -> tuple[str, int] | None:
    if b is None:
        return a
    if (a is None and sign < 0) or (a and a[0] != b[0]):
        raise _Unreadable  # vận tốc và các đại lượng ghép: chưa đọc
    power = (a[1] if a else 0) + sign * b[1]
    if power < 0:
        raise _Unreadable
    return (b[0], power) if power else None


def _value(tokens: list[_Token]) -> _Quantity:
    p = _Parser([t for t in tokens if t.kind != "note"])
    value = p.sum()
    if p.at != len(p.tokens):
        raise _Unreadable
    return value
