"""Chuẩn hóa phân số tiếng Việt, trích mệnh đề và kiểm chứng bằng `fractions.Fraction` (§11.2.5).

Thuần Python, không I/O, không LLM. Chạy trên text GỐC trong RAM, trước khi `safety_guard.redact()`
che PII. Hai điểm khác biệt quan trọng so với cách trích bằng một regex:

* Phân số được đọc theo token, nên "một phần hai một phần ba" ra 1/2 và 1/3 chứ không phải 1/21.
* Mỗi mệnh đề có `stance`. "Bơ bảo 1/3 lớn hơn 1/2 là sai" là bé BÁC BỎ mệnh đề, không phải bé dạy sai.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from math import gcd

from app.engine.number_check import Statement, statements

MAX_NUMBER = 100

UNITS = {
    "không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5,
    "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
}  # fmt: skip
_TENS = ("hai", "ba", "bốn", "năm", "sáu", "bảy", "bẩy", "tám", "chín")


PRIVATE_USE = re.compile("[\ue000-\uf8ff]")  # `_parse` và `safety_guard` mượn làm dấu giữ chỗ, nên bỏ khỏi lời bé trước


def strip_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt, giữ nguyên độ dài chuỗi (đầu vào dạng NFC)."""
    out = []
    for ch in text:
        if ch in "đĐ":
            out.append("d" if ch == "đ" else "D")
        else:
            base = unicodedata.normalize("NFD", ch)[0]
            out.append(base if len(base) == 1 else ch)
    return "".join(out)


def loosen(pattern: str) -> str:
    """Chữ có dấu trong mẫu khớp thêm dạng thiếu dấu của chính nó: "bốn" khớp cả "bon" và "bôn", không khớp "bón"."""
    return "".join(ch if (bare := strip_accents(ch)) == ch else f"[{ch}{bare}]" for ch in pattern)


# Cách bé gõ dấu trong một câu, và cách sửa mẫu tìm kiếm cho hợp
SPELLINGS: dict[str, Callable[[str], str]] = {"full": lambda p: p, "none": strip_accents, "some": loosen}


@dataclass(frozen=True)
class RawFraction:
    """Giữ tử/mẫu gốc: `Fraction(2, 4)` tự rút gọn nên không kiểm được mệnh đề về rút gọn."""

    num: int
    den: int
    span: tuple[int, int] = (0, 0)

    @property
    def valid(self) -> bool:
        return self.den != 0 and 0 <= self.num <= MAX_NUMBER and 1 <= self.den <= MAX_NUMBER

    @property
    def value(self) -> Fraction:
        return Fraction(self.num, self.den)

    @property
    def is_reduced(self) -> bool:
        return gcd(self.num, self.den) == 1

    def __str__(self) -> str:
        return f"{self.num}/{self.den}"


class Stance(StrEnum):
    ASSERTED = "asserted"  # bé khẳng định
    DENIED = "denied"  # bé bác bỏ ("1/3 lớn hơn 1/2 là sai", "1/3 không lớn hơn 1/2")
    QUOTED = "quoted"  # bé nhắc lời Bơ, chưa rõ thái độ
    QUESTION = "question"  # bé hỏi
    HYPOTHETICAL = "hypothetical"  # "nếu 1/3 lớn hơn 1/2 thì…"


@dataclass(frozen=True)
class Claim:
    kind: str  # number | compare | reduce_step | reduce_full | irreducible | shade | add | sub
    left: RawFraction
    op: str | None = None  # ">", "<", "=" (compare)
    right: RawFraction | None = None
    target: RawFraction | None = None  # phân số bé gọi tên cho hình đã tô (shade), hoặc kết quả phép tính (add, sub)
    stance: Stance = Stance.ASSERTED
    number: Statement | None = None  # kind "number": phép tính không có phân số, `number_check` đã xét

    def __str__(self) -> str:
        if self.number:
            return self.number.text
        if self.kind == "compare":
            return f"{self.left} {self.op} {self.right}"
        if self.kind.startswith("reduce"):
            return f"{self.left} → {self.right}"
        if self.kind in _SIGN:
            return f"{self.left} {'+' if self.kind == 'add' else '−'} {self.right} = {self.target}"
        if self.kind == "shade" and self.target:
            return f"tô {self.left} = {self.target}"
        return f"{self.kind} {self.left}"


_SIGN = {"add": 1, "sub": -1}
_OPS = {
    ">": ">", "lớn hơn": ">", "to hơn": ">", "nhiều hơn": ">", "bự hơn": ">", "hơn": ">",
    "<": "<", "bé hơn": "<", "nhỏ hơn": "<", "ít hơn": "<", "kém": "<",
    "=": "=", "bằng": "=", "bằng nhau": "=",
}  # fmt: skip


_BARE_OPS = {strip_accents(k): v for k, v in _OPS.items()}


def _op(said: str) -> str:
    return _BARE_OPS[strip_accents(said)]


def verify(claim: Claim) -> bool | str | None:
    """True/False, "invalid_input" (mẫu 0 hoặc vượt biên), hoặc None nếu không áp dụng."""
    if claim.number:
        return claim.number.truth
    if _subtracted_to_zero(claim):
        return False
    parts = [f for f in (claim.left, claim.right, claim.target) if f is not None]
    if any(not f.valid for f in parts):
        return "invalid_input"
    left, right = claim.left, claim.right
    if claim.kind == "compare" and right is not None and claim.op in _OPS:
        op = _OPS[claim.op]
        return {">": left.value > right.value, "<": left.value < right.value, "=": left.value == right.value}[op]
    if claim.kind == "reduce_step" and right is not None:
        return left.value == right.value and right.den < left.den
    if claim.kind == "reduce_full" and right is not None:
        return left.value == right.value and right.is_reduced and right.den < left.den
    if claim.kind in _SIGN and right is not None and claim.target is not None:
        return left.value + _SIGN[claim.kind] * right.value == claim.target.value
    if claim.kind == "irreducible":
        return left.is_reduced
    if claim.kind == "shade" and claim.target is not None:
        return left.value == claim.target.value
    return None


def _subtracted_to_zero(claim: Claim) -> bool:
    """ "5/8 − 2/8 = 3/0": bé trừ luôn hai mẫu số. Mẫu số 0 ở chỗ khác thì chỉ là nói chưa rõ."""
    a, b, t = claim.left, claim.right, claim.target
    if claim.kind != "sub" or b is None or t is None or not (a.valid and b.valid):
        return False
    return a.den == b.den and (t.num, t.den) == (a.num - b.num, 0)


def child_is_right(claim: Claim) -> bool | None:
    """Điều BÉ khẳng định có đúng không. None nếu bé không đưa ra khẳng định kiểm chứng được."""
    truth = verify(claim)
    if not isinstance(truth, bool):
        return None
    if claim.stance is Stance.ASSERTED:
        return truth
    if claim.stance is Stance.DENIED:
        return not truth
    return None


def claim_kind(claim: Claim) -> str:
    """Loại mệnh đề, dùng để nối với `knowledge_units.claim_kinds_json` (§11.2.6)."""
    if claim.kind.startswith("reduce"):
        return "reduce"
    if claim.kind in _SIGN and claim.right is not None:
        return f"{claim.kind}_same_den" if claim.left.den == claim.right.den else f"{claim.kind}_other"
    if claim.kind != "compare" or claim.right is None:
        return claim.kind
    return "equal" if _OPS.get(claim.op or "") == "=" else _compared(claim) or "compare_other"


def _compared(claim: Claim) -> str | None:
    if claim.kind != "compare" or claim.right is None:
        return None
    if claim.left.den == claim.right.den:
        return "compare_same_den"
    return "compare_same_num" if claim.left.num == claim.right.num else None


def claim_kinds(claim: Claim) -> set[str]:
    """Mọi loại mà mệnh đề thuộc về: "1/3 = 1/2" vừa là bằng nhau, vừa là chuyện hai phân số cùng tử số."""
    return {claim_kind(claim), _compared(claim) or claim_kind(claim)}


CLAIM_KINDS = frozenset(
    {
        "compare_same_den", "compare_same_num", "compare_other", "equal", "reduce", "irreducible", "shade",
        "add_same_den", "add_other", "sub_same_den", "sub_other",
    }
)  # fmt: skip


def match_detector(claim: Claim, kind: str) -> bool:
    """Mệnh đề (sai) có khớp mẫu lỗi đã biết không. Không xét `stance`."""
    if verify(claim) is not False:
        return False
    a, b, op = claim.left, claim.right, _OPS.get(claim.op or "")
    if kind == "NUM_DEN_SWAP":
        t = claim.target
        return claim.kind == "shade" and t is not None and (t.num, t.den) == (a.den, a.num)
    if b is None:
        return False
    if claim.kind in _SIGN and claim.target is not None:
        if _subtracted_to_zero(claim):
            return kind == "OP_ON_DENOMINATORS"
        # So theo giá trị: bé cộng nhầm 2/9 + 4/9 = 6/18 rồi rút gọn thành 1/3 vẫn là lỗi đó
        num = a.num + _SIGN[claim.kind] * b.num
        if kind == "OP_ON_DENOMINATORS":
            dens = {a.den + b.den} | ({abs(a.den - b.den)} if claim.kind == "sub" else set())
        elif kind == "OP_WITHOUT_COMMON_DEN":
            dens = {a.den, b.den} if a.den != b.den else set()
        else:
            return False
        return any(den and claim.target.value == Fraction(num, den) for den in dens)
    if claim.kind == "compare":
        if kind == "SAME_DEN_SMALLER_NUM_BIGGER":
            return a.den == b.den and a.num != b.num and op in (">", "<")
        if kind == "SAME_NUM_BIGGER_DEN_BIGGER":
            return a.num == b.num and a.den != b.den and op in (">", "<")
        if kind == "SAME_NUM_CLAIM_EQUAL":
            return a.num == b.num and a.den != b.den and op == "="
        if kind == "EQUAL_BY_SAME_DIFFERENCE":
            return op == "=" and a.num != b.num and a.den - a.num == b.den - b.num
        if kind == "EQUAL_CLAIM_ORDER":
            return op in (">", "<") and a.value == b.value
    if kind == "REDUCE_BY_SUBTRACTION":
        return claim.kind.startswith("reduce") and a.num - b.num == a.den - b.den > 0
    if kind == "REDUCE_ONLY_ONE_SIDE" and (claim.kind.startswith("reduce") or op == "="):
        only_num = a.den == b.den and a.num != b.num and _divides(a.num, b.num)
        only_den = a.num == b.num and a.den != b.den and _divides(a.den, b.den)
        return only_num or only_den
    return False


DETECTOR_KINDS = frozenset(
    {
        "NUM_DEN_SWAP", "SAME_DEN_SMALLER_NUM_BIGGER", "SAME_NUM_BIGGER_DEN_BIGGER", "SAME_NUM_CLAIM_EQUAL",
        "REDUCE_BY_SUBTRACTION", "REDUCE_ONLY_ONE_SIDE", "EQUAL_BY_SAME_DIFFERENCE", "EQUAL_CLAIM_ORDER",
        "OP_ON_DENOMINATORS", "OP_WITHOUT_COMMON_DEN",
    }
)  # fmt: skip


def _divides(x: int, y: int) -> bool:
    lo, hi = sorted((x, y))
    return lo > 0 and hi % lo == 0


# --------------------------------------------------------------------------------------------------
# Từ vựng: dựng ba bản theo `SPELLINGS`. Bỏ dấu làm "tư"/"tử", "sáu"/"sau" trùng nhau, nên câu viết đủ dấu chỉ khớp
# đúng dấu; câu thiếu dấu vài chữ thì chữ nào có dấu vẫn phải đúng dấu.
# --------------------------------------------------------------------------------------------------

_MARK = "\ue000"  # ký tự vùng riêng: mỗi phân số trong câu được thay bằng một dấu _MARK + i
_MARKS = "\ue000-\ue0ff"


class _Vocab:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        f = str if kind == "full" else strip_accents  # cách đọc số: `number` đã đưa từng chữ về dạng này
        self.units = {f(k): v for k, v in UNITS.items()}
        self.tens = {f(w) for w in _TENS}
        self.khong, self.mot_word = f("không"), f("một")
        self.muoi, self.muoi_flat, self.tram = f("mười"), f("mươi"), f("trăm")

        self.known: set[str] = set()  # mọi từ có trong các mẫu

        def words(text: str) -> set[str]:
            """Các từ này, viết theo cách gõ dấu của câu."""
            self.known |= set(text.split())
            return (set(text.split()) if kind != "none" else set()) | {f(w) for w in text.split()}

        def rx(pattern: str) -> re.Pattern[str]:
            self.known |= set(re.findall(r"[^\W\d_]+", re.sub(r"\\[a-z]", " ", pattern)))
            return re.compile(SPELLINGS[kind](pattern))

        self.number_words = words(" ".join(UNITS) + " mười mươi trăm")
        self.phan, self.over = words("phần"), words("phần trên /")
        self.nua, self.mot = words("nửa"), words("một 1")
        self.divide_words, self.ngay = words("chia làm thành ra đều"), words("ngày sinh mùng")
        # "một phần sau đó", "hai phần tam giác" trong câu có dấu: không phải "sáu", "tám"
        self.not_a_number = rx(r"\bsau (?:đó|khi|này|cùng|nữa)\b|\btam giác\b") if kind == "some" else None

        no = r"(?:không|hông|hổng|hong|hem|ko|k)"  # bé gõ tắt hoặc nói giọng miền Nam
        # Tên vật đi liền phân số: "1/3 cái bánh ít hơn 1/2 cái bánh". Kèm từ chỉ cỡ thì có thể là hai cái khác cỡ
        self.thing = rx(
            r"\s+(?:của\s+)?(?:một\s+)?(?:(?:cái|chiếc|miếng|thanh|quả|trái|tờ)\s+)?"
            r"(bánh (?:pizza|kem)|bánh|pizza|kẹo|sô cô la|táo|cam|dưa hấu|dưa|giấy|băng giấy|hình tròn|hình vuông|hình chữ nhật)\b"
            r"(?!\s+(?:to|lớn|nhỏ|bé|bự|khác)\b(?!\s+hơn))"
        )

        word = "|".join(sorted((re.escape(w) for w in self.number_words), key=len, reverse=True))
        num = rf"(?:\d{{1,3}}|(?:{word})(?:\s+(?:{word})){{0,2}})"
        self.shade_split = rx(
            rf"\bchia\b(?:\s+[^\W\d]+){{0,5}}?\s+({num})\s+phần(?P<mid>[^.?!;]*?)"
            rf"\b(?:tô|lấy|ăn|cắt|tô màu)\b(?:\s+[^\W\d]+){{0,3}}?\s+({num})\s+phần(?!\s+{num}\b)"
        )
        self.shade_in = rx(rf"(?<!\w)({num})\s+phần\s+trong\s+(?:tổng\s+)?(?:số\s+)?({num})\s+phần")
        self.uneven = rx(rf"(?:{no}|chẳng)\s+(?:bằng|đều)")

        fill = r"(?:thì|sẽ|là|phải|cũng|mới|vẫn|nó|phân số|cái|luôn|chắc chắn|rõ ràng|đang|lại|có)"
        neg = rf"(?:{no} phải|{no} thể|{no}|làm sao(?: mà)?|chẳng|chả|đâu có|đâu phải|đâu|chưa)"
        op = r"(lớn hơn|to hơn|nhiều hơn|bự hơn|bé hơn|nhỏ hơn|ít hơn|kém|hơn|bằng nhau|bằng|>|<|=)"
        self.pair = rx(rf"\s*(?:{fill}\s+)*({neg}\s+)?(?:{fill}\s+)*{op}\s*(?:so với|với|cả)?\s*(?:{fill}\s*)*")
        self.conj = rx(rf"\s*(?:và|với|,)\s*(?:{fill}\s*)*")
        self.after_equal = rx(rf"\s*(?:{fill}\s+)*({neg}\s+)?(?:{fill}\s+)*(?:bằng nhau|như nhau|giống nhau|ngang nhau)")
        self.after_op = rx(rf"\s*(?:{fill}\s+)*({neg}\s+)?(?:{fill}\s+)*(lớn hơn|to hơn|nhiều hơn|bé hơn|nhỏ hơn|ít hơn)")
        self.or_op = rx(rf"\s*,?\s*(?:hay|hoặc)\s+(?:là\s+)?{op}")  # "1/3 lớn hơn hay bé hơn 1/2": bé hỏi
        self.or_side = rx(rf"[{_MARKS}]\s*,?\s*(?:hay|hoặc)\s+(?:là\s+)?[{_MARKS}]")  # "1/3 hay 1/2 lớn hơn"
        gives = r"(?:được|thành|là|ra|còn|bằng|về|tới|đến|=|->|→)"
        self.reduce_mid = rx(
            rf"\s*(?:{fill}\s+)*(?:được\s+)?(?:rút gọn|thu gọn|giản ước)\s*(?:xong\s+|thì\s+|đi\s+)*(?:{gives}\s*)*(?:{fill}\s*)*"
        )
        self.reduce_pre = rx(r"(?:rút gọn|thu gọn|giản ước)\s*(?:phân số)?\s*$")
        self.gives = rx(rf"\s*(?:(?:thì|mình|sẽ|xong|ta|con|em)\s+)*{gives}(?:\s*{gives})*\s*(?:{fill}\s*)*")
        self.full = rx(r"tối giản")
        self.irreducible = rx(rf"\s*(?:{fill}\s+)*({neg}\s+)?(?:{fill}\s+)*(?:đã\s+)?tối giản")
        self.no_more = rx(rf"\s*(?:thì\s+)?{no}\s+(?:thể\s+)?rút gọn\s+(?:được\s+)?(?:nữa|thêm)")
        self.scale = rx(r"\b(?:nhân|chia)\b")
        self.scale_mid = rx(rf"[^{_MARKS}]*?{gives}\s*(?:{fill}\s*)*")
        self.has_order = rx(r"lớn hơn|bé hơn|nhỏ hơn|to hơn|nhiều hơn|ít hơn|<|>")
        self.shade_target = rx(
            r"\s*,?\s*(?:(?:thì|nên|mình|ta|bơ|em|con|viết|đọc|gọi|là|được|bằng|có|phân số|tức|nghĩa|chỉ|=)\s*)+"
        )

        self.clause = rx(r"[,;:]|\b(?:nhưng|mà|còn|vì|nên|tại|bởi|do)\b")
        not_so = (
            rf"(?:{no}|đâu) (?:phải|có)(?=\s*(?:đâu|bơ|vậy|thế|mà|nha|vì|$|[.,;!?…]))"  # "không phải lớn hơn" là nói tiếp
        )
        wrong = (  # "sai đâu mà sai" thì không phải là bác
            r"(?:(?:sai|nhầm|trật|bậy)(?!\s+(?:sao|đâu|gì|ở|chỗ nào|hồi nào))"
            rf"|(?:{no}|chưa|đâu|đâu có|chẳng|chả) đúng|có đúng đâu|{not_so})"
        )
        so = r"\s*(?:(?:,\s*)?(?:(?:như|cái)\s+)?(?:vậy|thế|đó|này|ấy|nha|nhé)\b)?\s*"  # "1/3 lớn hơn 1/2 như vậy là sai"
        bo = r"bơ\s+(?:ơi\s+)?(?:(?:nói|bị|lại)\s+)?"
        self.deny_after = rx(
            rf"{so}(?:(?:hả|hở|à|ư)\s*,?)?\s*(?:là|thì|nghe|bị)?\s*(?:(?:là\s+)?{bo}|bị\s+)?(?:{wrong}|{no} được)"
        )
        # "1/3 có lớn hơn 1/2 đâu", "1/3 lớn hơn 1/2 sao được"
        self.not_at_all = rx(r"\s*(?:đâu\b(?!\s+(?:phải|có|sai|nhầm|đúng))|hồi nào|bao giờ đâu|sao (?:mà )?được)")
        # "1/3 bé hơn 1/2 Bơ sai rồi": bé nói điều đúng rồi chê Bơ, hay nhắc câu sai của Bơ để bác? Cả hai đều có.
        # Tiếng nói chuyển thành chữ không có dấu phẩy, nên không dựa vào chỗ ngắt
        self.two_ways = rx(
            rf"{so}(?:,\s*{wrong}|,?\s*(?:là\s+)?{bo}{wrong}|{wrong}\s+(?:rồi|bét)"
            # "…, ý lộn, …", "…, à không, …": bé tự sửa lời mình
            rf"|\s*,?\s*(?:à|ý|í|ủa)\s*,?\s*(?:lộn\b(?!\s+hơn)|nhầm\b|{no}(?=[,\s]*(?:phải[,\s]*)?[{_MARKS}])))"
        )
        self.full_stop = rx(rf"[.!?…]+(?=\s*(?:{bo})?{wrong})")  # "1/3 lớn hơn 1/2. Bơ sai rồi!" vẫn là một câu bác
        self.affirm_after = rx(rf"\s*,?\s*(?:là|thì|mới)?\s*(?:đúng|chính xác|chuẩn)(?!\s*(?:{no}\b|chưa|hả|à))")
        self.deny_before = rx(
            rf"(?:{no} phải|đâu phải|làm gì có(?: chuyện)?|(?:{no}|đâu) có chuyện|sai khi nói|ai (?:bảo|nói)|đừng (?:có )?(?:nói|nghĩ|tưởng)"
            rf"|(?:{no}|đâu có) (?:nghĩ|tin))\s*(?:là|cứ|rằng)?\s*$"
        )
        self.maybe_deny_before = rx(rf"\b(?:đâu|{no}) có\s*$")  # "đâu có 1/2 lớn hơn 1/3 mà" có thể là "đâu có, …"
        self.quote_before = rx(r"\bbơ\b[^.?!]*?\b(?:nói|bảo|nghĩ|cho|tưởng|thấy|chọn)\b(?!.*\b(?:sai|trật|bậy)\b)")
        # Bé kể một điều nhầm, chưa chắc đó là điều bé đang dạy: đúng thì ghi nhận, sai thì bỏ qua
        self.not_own_view = rx(
            rf"(?:\b(?:tưởng|nhầm|(?:nói|nghĩ|dạy|nhớ|hay|bị) lộn|{no} phải)|\bbạn\b(?! nhỏ)(?:\s+\w+){{0,2}}\s+(?:nói|bảo|nghĩ)"
            r"|\bđừng\b[^.?!]*\bmà\s+(?:nói|bảo|nghĩ))"
            r"\s*(?:là|rằng)?\s*$"
        )
        self.side_of = rx(r"\b(?:tử|mẫu)(?: số)?\s+của(?:\s+phân số)?\s*$")
        self.question_before = rx(rf"\b(?:tại sao|vì sao|sao|có phải|(?:{no}|chưa) chắc)\b")
        self.how_could = rx(rf"\s*được\b(?!\s+(?:{no}|hả|hở|chưa)\b)")  # "sao 1/3 lớn hơn 1/2 được"
        self.how_before = rx(r"\bsao mà\s*$")
        self.only_now = rx(r"\bmới\b")
        self.question_after = rx(rf"\b(?:hả|hở|à|{no}|chưa|nhỉ|hay sao)(?:\s+(?:bơ|ơi|ạ|nhỉ|ta|vậy|thế|hả))*\s*$")
        self.hypothetical = rx(r"\b(?:nếu|giả sử|lỡ như)\b[^,]*$")
        # "nếu cùng tử số thì 1/2 lớn hơn 1/3": bé đang dạy quy tắc, vế sau "thì" là khẳng định
        self.rule_then = rx(r"\b(?:cùng|giống|bằng nhau)\b[^,]*\bthì\b[^,]*$")

        # Phân số là một số hạng của phép tính, hoặc phần lẻ của hỗn số: "1/4 + 1/4 = 2/4" không so sánh 1/4 với 2/4
        plus = r"(?:[+\-−×x*]|cộng(?:\s+với)?|trừ(?:\s+đi)?|nhân(?:\s+với)?|lần)"
        whole = rf"(?:\d{{1,3}}|(?!không\b)(?:{word}))"
        self.operand_before = rx(
            rf"(?:(?<!\w){whole}\s*{plus}|(?<!\w){whole}(?:\s+và)?|[{_MARKS}]\s*(?:{plus}|:|chia(?:\s+cho)?|của))\s*$"
        )
        self.operand_after = rx(rf"\s*(?:{plus}|:|chia(?:\s+cho)?)\s*[{_MARKS}]")
        self.names_a_side = rx(r"\b(?:tử|mẫu|cả|mỗi|chỉ)\b")

        # Phép cộng, trừ hai phân số: "1/5 cộng 2/5", "tổng của 1/5 và 2/5", "1/5 với 2/5 gộp lại"
        self.plus = rx(r"\s*(?:rồi\s+)?(?:\+|cộng(?:\s+(?:với|thêm|cho))?|thêm)\s*")
        self.minus = rx(r"\s*(?:rồi\s+)?(?:[-−–]|trừ(?:\s+(?:đi|cho))?|bớt(?:\s+đi)?)\s*")
        of = r"(?:\s+(?:của|hai phân số|phân số))*\s*$"
        self.sum_of, self.minus_of = rx(rf"\b(?:tổng|cộng){of}"), rx(rf"\b(?:hiệu|trừ){of}")
        self.with_ = rx(r"\s*(?:và|với|cho|cùng)\s*")
        self.together = rx(r"\s*(?:cộng|gộp)\s+(?:lại|vào nhau|với nhau)\b")
        # Số tự nhiên duy nhất đọc được: 1 ở "1/2 + 1/2 = 1" và "1 − 1/4 = 3/4". Theo sau phải hết câu hoặc là từ nối, để
        # không nhầm với "1 cái bánh", "1 phần 4"
        self.sum_is_one = rx(
            rf"([{_MARKS}][^{_MARKS}.?!;]{{1,20}}[{_MARKS}][^{_MARKS}.?!;]{{0,30}}?(?:=|\b(?:bằng|là|được|ra|còn|thành))\s*)(?:1|một)"
            r"(?=\s*(?:$|[;!?…)]|[.,](?!\d)|(?:vì|nên|mà|nhưng|tại|do|đó|nha|nhé|nè|ạ|bơ|rồi|luôn|chứ|đúng|sai|là|hả)\b))"
        )
        self.one_minus = rx(
            r"((?:^|[.,;!?…]|\b(?:lấy|thì|là|vì|dụ|tính|bơ|ơi|nha|nè|có))\s*)(?:1|một)"
            rf"(?=\s*(?:[-−–]|trừ(?:\s+đi)?)\s*[{_MARKS}])"
        )
        # Lời nối dài tùy ý ("thì mình được kết quả là") đọc theo từng từ: biểu thức lồng nhau sẽ chạy rất lâu
        # với câu lặp từ, mà đây là lời gõ tự do
        self.gives_words = words("được thành là ra còn bằng về tới đến = -> →")
        self.negations = words("không hông hổng hong hem ko k chẳng chả chưa đâu")
        self.is_not = rx(rf"{no} phải")  # "1/5 cộng 2/5 không phải 3/10"
        self.joiners = (
            self.gives_words
            | self.negations
            | words(
                ", thì sẽ phải cũng mới vẫn nó phân số cái luôn chắc chắn rõ ràng đang lại có mình ta con em bơ xong "
                "cộng gộp tính vào nhau với cho kết quả đáp án tổng hiệu mẫu sang"
            )
        )
        # Một từ lạ giữa hai phân số ("1/2 công 1/6 bằng 4/6") thường là dấu phép tính gõ hoặc nghe nhầm
        self.stray = rx(r"\s*([^\W\d_]+)(?:\s+(?:đi|với|thêm|cho))?\s*")
        self.connectors = words(
            "và với vì thì mà nên là do tại còn nhưng hay hoặc nhé nha nè đó á ạ rồi bởi nếu khi như cũng có chứ được "
            "bằng thành ra sang tức"
        )
        # Quy đồng: "1/2 quy đồng thành 3/6", "đổi 1/2 và 1/3 thành 3/6 và 2/6"
        self.turn_words = words("quy đồng đổi viết chuyển biến")
        turn = r"(?:quy đồng|đổi|viết|chuyển|biến)"
        self.turn_before = rx(rf"\b{turn}(?:\s+(?:mẫu số|hai|phân số|của))*\s*$")
        self.den_talk = rx(r"\b(?:mẫu|tử|quy đồng)\b")

    def number(self, tokens: list[str]) -> int | None:
        if self.kind != "full" and len(tokens) == 2 and tokens[1] == "tu" and tokens[0] in self.tens:
            return None  # "ba phan nam tu bang nhau": chữ "tử", không phải 54
        return parse_vn_int(tokens if self.kind == "full" else [strip_accents(t) for t in tokens], self)


_VOCABS = {kind: _Vocab(kind) for kind in SPELLINGS}

# Câu có dấu mà lẫn một chữ như "khong", "phan", "hieu" là câu gõ thiếu dấu vài chỗ. Những chữ vốn viết đúng như vậy
# ("con trai", "hôm qua", "quả nho") thì không nói lên điều gì, trừ khi chữ đứng cạnh cho biết
_KNOWN = _VOCABS["full"].known | set("biết hiểu chịu gợi giải giúp giùm dùm học bài câu".split())
_REAL_WORDS = set(
    "a an ban bay be bi ca cha chi chu co cu cua da di gia gian ha ho hon keo lai lan lo lon ma mau minh nam nay nhi nho no qua sau "
    "tai tam tao thanh thay thi tinh trai tu u vi".split()
)
_BARE = {strip_accents(w) for w in _KNOWN} - _KNOWN - _REAL_WORDS
_LEFT_BARE = re.compile(
    r"\b(?:(?<!tí )hon|(?:lon|be|nho) hơn|(?:mau|tu) số|(?:phần|trên) (?:tu|nam|sau|bay|tam)|(?<!cô )la|(?:bơ|ai) bao|gia sử"
    r"|(?:số|mẫu|tử) cua|(?:tử|mẫu|tu|mau) so(?! (?:với|sánh))|(?:à|ý|í|ủa|nói|nghĩ|dạy|nhớ|hay|bị) lon(?! (?:hơn|nhất))|a (?:không|hông|nhầm|lộn)|ban (?:con|em|mình|nào|hay)"
    r"|(?:cái|như) (?:do|nay)|bi (?:sai|nhầm|lộn)|co (?:chuyện|nói|đâu|phải|đúng|sai|lớn|bé|nhỏ|bằng|một|\d+)|kho quá|khó qua|(?:\d|hai|ba|bốn|tư|năm) qua"
    r"|vi(?! (?:khuẩn|tính|rút|phạm|trùng|sinh)))\b|\b(?:ha|ho|nhi|a|u)(?: b[ơo])?\W*$"
)


def spelling(text: str) -> str:
    """ "full", "none" (câu không có dấu nào) hoặc "some" (gõ thiếu dấu vài chữ)."""
    if strip_accents(text) == text:
        return "none"
    low = text.lower()
    return "some" if not _BARE.isdisjoint(_LETTERS.findall(low)) or _LEFT_BARE.search(low) else "full"


_LETTERS = re.compile(r"[^\W\d_]+")
_TOKEN = re.compile(r"\d+|[^\W\d_]+|[^\w\s]", re.UNICODE)
_FULL_DATE = re.compile(r"(?<!\d)\d{1,2}\s*([/\-])\s*\d{1,2}\s*(?:\1\s*\d{2,4}|[/\-]\s*\d{4})(?!\d)")


_BARE_HALF = re.compile(
    r"(?<!duoc )(?<!them )(?<!lan )(?<!gi )(?<!het )nua (?:cai|chiec|qua|trai|mieng|banh|hinh|lon|be|nho|to|nhieu|it|bang)\b"
)


def parse_vn_int(tokens: list[str], vocab: _Vocab | None = None) -> int | None:
    """0–100: 'mười hai'=12, 'hai mươi mốt'='hai mốt'=21, 'một trăm'=100. Không parse được → None."""
    v = vocab or _VOCABS["full"]
    if len(tokens) == 1:
        if tokens[0].isdigit():
            value = int(tokens[0])
            return value if value <= MAX_NUMBER else None
        if tokens[0] == v.muoi:
            return 10
        if tokens[0] == v.tram:
            return 100
        return v.units.get(tokens[0])
    if any(t.isdigit() for t in tokens) or tokens[-1] == v.khong:
        return None  # "ba không lớn hơn…": "không" là phủ định, không phải số 0
    if tokens[-1] == v.tram:
        return 100 if len(tokens) == 2 and v.units.get(tokens[0]) == 1 else None
    if tokens[0] == v.muoi and tokens[0] != v.muoi_flat:
        return 10 + v.units[tokens[1]] if len(tokens) == 2 and tokens[1] in v.units else None
    if len(tokens) == 2 and tokens[0] == v.muoi and tokens[1] in v.units:  # không dấu: "muoi hai" = 12
        return 10 + v.units[tokens[1]]
    if tokens[0] in v.tens and tokens[1] == v.muoi_flat:
        if len(tokens) == 2:
            return v.units[tokens[0]] * 10
        return v.units[tokens[0]] * 10 + v.units[tokens[2]] if tokens[2] in v.units else None
    # Dạng tắt: "hai tư", "hai mốt". Không ai nói "hai một" cho 21
    if len(tokens) == 2 and tokens[0] in v.tens and tokens[1] in v.units and tokens[1] != v.mot_word:
        return v.units[tokens[0]] * 10 + v.units[tokens[1]]
    return None


@dataclass(frozen=True)
class _Tok:
    text: str
    start: int
    end: int


@dataclass
class _Parsed:
    vocab: _Vocab
    fractions: list[RawFraction]
    shaded: set[int]  # chỉ số phân số đến từ "chia N phần, tô M phần"
    marked: str  # câu đã thay phân số bằng ký tự đánh dấu
    normalized: str  # câu đã thay phân số bằng "a/b"
    ones: list[RawFraction]  # số 1 trong phép cộng, trừ; đánh dấu tiếp sau `fractions`


def _parse(text: str) -> _Parsed:
    text = PRIVATE_USE.sub("", unicodedata.normalize("NFC", text))
    low = text.lower()
    if len(low) != len(text):  # hiếm: ký tự đổi độ dài khi hạ chữ thường
        text = low
    vocab = _VOCABS[spelling(low)]
    found: list[tuple[int, int, int, int, bool]] = []  # start, end, num, den, is_shade
    blocked = [m.span() for rx in (_FULL_DATE, vocab.not_a_number) if rx for m in rx.finditer(low)]

    def overlaps(a: int, b: int) -> bool:
        return any(a < e and s < b for s, e in blocked)

    def number(raw: str) -> int | None:
        return vocab.number(raw.split())

    for match in vocab.shade_split.finditer(low):
        den, num = number(match.group(1)), number(match.group(3))
        if den is not None and num is not None and not vocab.uneven.search(match.group("mid")):
            found.append((*match.span(), num, den, True))
            blocked.append(match.span())
    for match in vocab.shade_in.finditer(low):
        num, den = number(match.group(1)), number(match.group(2))
        if den is not None and num is not None and not overlaps(*match.span()):
            found.append((*match.span(), num, den, True))
            blocked.append(match.span())

    tokens = [_Tok(m.group(), m.start(), m.end()) for m in _TOKEN.finditer(low)]
    used_until = 0  # token đã thuộc phân số trước thì không dùng lại
    for i, tok in enumerate(tokens):
        if tok.text in vocab.nua:
            j = i - 1 if i > used_until and tokens[i - 1].text in vocab.mot else i
            if j == i and tok.text == "nua" and (vocab.kind == "some" or not _BARE_HALF.match(low, tok.start)):
                continue  # "khong rut gon duoc nua": chữ "nữa"
            if i >= used_until and not overlaps(tokens[j].start, tok.end):
                found.append((tokens[j].start, tok.end, 1, 2, False))
                used_until = i + 1
            continue
        if tok.text not in vocab.over:
            continue
        left = _read_number(tokens, i, vocab, lo=used_until, forward=False, slash=tok.text == "/")
        right = _read_number(tokens, i, vocab, lo=used_until, forward=True, slash=tok.text == "/")
        if left is None or right is None:
            continue
        (num, first), (den, last) = left, right
        if overlaps(tokens[first].start, tokens[last].end):
            continue
        if tok.text in vocab.phan and _is_partition(tokens, first, vocab):
            continue  # "chia 3 phần một bạn lấy…" không phải 3/1
        if tok.text == "/" and first > 0 and tokens[first - 1].text in vocab.ngay:
            continue  # "ngày 3/4"
        found.append((tokens[first].start, tokens[last].end, num, den, False))
        used_until = last + 1

    found.sort()
    things = [vocab.thing.match(low, end) for _, end, *_ in found]
    if len({strip_accents(m.group(1)) for m in things if m}) > 1:
        things = [None] * len(found)  # "1/3 quả dưa lớn hơn 1/2 quả cam": hai vật khác nhau thì không so được
    fractions, shaded, marked, normalized, pos, skip = [], set(), [], [], 0, 0
    for index, (start, end, num, den, is_shade) in enumerate(found):
        fractions.append(RawFraction(num, den, (start, end)))
        if is_shade:
            shaded.add(index)
        marked += [low[skip:start], chr(ord(_MARK) + index)]
        normalized += [text[pos:start], f"{num}/{den}"]
        pos = end
        skip = m.end() if (m := things[index]) else end
    marked.append(low[skip:])
    normalized.append(text[pos:])
    ones: list[RawFraction] = []

    def whole(match: re.Match[str]) -> str:
        ones.append(RawFraction(1, 1))
        return match.group(1) + chr(ord(_MARK) + len(fractions) + len(ones) - 1)

    sentence = vocab.one_minus.sub(whole, vocab.sum_is_one.sub(whole, "".join(marked)))
    return _Parsed(vocab, fractions, shaded, sentence, "".join(normalized), ones)


def _read_number(
    tokens: list[_Tok], sep: int, vocab: _Vocab, *, lo: int, forward: bool, slash: bool
) -> tuple[int, int] | None:
    """Đọc số liền kề dấu phân số. Trả (giá trị, chỉ số token xa nhất)."""

    def ok(t: _Tok) -> bool:
        return t.text.isdigit() or (not slash and t.text in vocab.number_words)

    for size in (3, 2, 1):
        if forward:
            first, last = sep + 1, sep + size
            if last >= len(tokens):
                continue
            # "hai | một phần ba": token cuối thuộc phân số kế tiếp thì rút ngắn lại
            if size > 1 and last + 1 < len(tokens) and tokens[last + 1].text in vocab.over:
                continue
        else:
            first, last = sep - size, sep - 1
            if first < lo:
                continue
        chunk = tokens[first : last + 1]
        if not all(ok(t) for t in chunk) or (forward and size == 1 and strip_accents(chunk[0].text) == "khong"):
            continue  # "4 phần không đều" không phải 4/0
        if size == 1 and chunk[0].text.isdigit() and int(chunk[0].text) <= 999:
            return int(chunk[0].text), first if not forward else last
        value = vocab.number([t.text for t in chunk])
        if value is not None:
            return value, first if not forward else last
    return None


def _is_partition(tokens: list[_Tok], first: int, vocab: _Vocab) -> bool:
    i, seen = first - 1, False
    while i >= 0 and tokens[i].text in vocab.divide_words:
        seen = seen or tokens[i].text == "chia"
        i -= 1
    return seen


def normalize(text: str) -> tuple[str, list[RawFraction]]:
    """Thay mọi cách nói phân số bằng 'a/b' và trả danh sách phân số (tử/mẫu gốc)."""
    parsed = _parse(text)
    return parsed.normalized, parsed.fractions


# --------------------------------------------------------------------------------------------------
# Trích mệnh đề
# --------------------------------------------------------------------------------------------------

_SENTENCE = re.compile(r"[^.!?…\n]+[.!?…]*")


def extract_claims(text: str) -> list[Claim]:
    parsed = _parse(text)
    claims: list[Claim] = []
    for match in _SENTENCE.finditer(parsed.vocab.full_stop.sub(",", parsed.marked)):
        claims += _sentence_claims(match.group(), parsed)
    return claims or _number_claims(parsed)


_FULL_STOP = re.compile(r"[.!?…]+(?=\s|$)|\n")


def _number_claims(parsed: _Parsed) -> list[Claim]:
    """Phép tính với số tự nhiên, số thập phân, số đo. Chỉ xét khi câu không có mệnh đề phân số nào: "3 lớn hơn 2, nên
    1/3 lớn hơn 1/2" là lời về phân số."""
    text, out = parsed.normalized.lower(), []
    for said in statements(text):
        if re.search(r"/(?!giờ|phút|giây|h\b|s\b)", said.text) and not re.search("[,%]", said.text):
            continue  # phép tính toàn phân số mà phần trên không đọc được: để nguyên. "3/4 = 0,75" thì xét
        start, end = said.span
        first = max((m.end() for m in _FULL_STOP.finditer(text, 0, start)), default=0)
        last = next((m.end() for m in _FULL_STOP.finditer(text, end)), len(text))
        stance = _stance(text[first:last], start - first, end - first, parsed.vocab)
        if stance is None:
            stance = Stance.ASSERTED if said.truth else Stance.DENIED
        if said.denied and stance in (Stance.ASSERTED, Stance.DENIED):
            stance = Stance.DENIED if stance is Stance.ASSERTED else Stance.ASSERTED
        out.append(Claim("number", RawFraction(0, 1), stance=stance, number=said))
    return out


def _sentence_claims(sentence: str, parsed: _Parsed) -> list[Claim]:
    v, fr, count = parsed.vocab, [*parsed.fractions, *parsed.ones], len(parsed.fractions)
    marks = [(m.start(), ord(m.group()) - ord(_MARK)) for m in re.finditer(f"[{_MARKS}]", sentence)]
    out: list[Claim] = []
    full = v.full.search(sentence) is not None

    operations, operands = _operations(sentence, marks, v)

    def add(claim: Claim, start: int, end: int, negated: bool = False) -> None:
        if claim.kind == "compare" and (v.operand_before.search(sentence[:start]) or v.operand_after.match(sentence, end)):
            return
        if claim.kind == "compare" and claim.op != "=" and v.side_of.search(sentence[:start]):
            return  # "mẫu số của 1/3 lớn hơn mẫu số của 1/2"
        emphatic = v.not_at_all.match(sentence, end) is not None
        stance = _stance(sentence, start, end, v)
        if stance is None:  # hai cách hiểu: chọn cách mà bé đúng
            stance, negated = (Stance.DENIED if verify(claim) is False else Stance.ASSERTED), False
            emphatic = False
        if negated and stance in (Stance.ASSERTED, Stance.DENIED):
            stance = Stance.DENIED if stance is Stance.ASSERTED else Stance.ASSERTED
        elif emphatic and stance is Stance.ASSERTED:  # "không phải 1/3 lớn hơn 1/2 đâu" chỉ là bác một lần
            stance = Stance.DENIED
        elif stance is Stance.ASSERTED and verify(claim) is False and v.not_own_view.search(sentence[:start]):
            stance = Stance.QUOTED
        out.append(replace(claim, stance=stance))

    for kind, i, j, k, negated in operations:
        first, last = min(marks[i][0], marks[k][0]), max(marks[j][0], marks[k][0])
        claim = Claim(kind, fr[marks[i][1]], right=fr[marks[j][1]], target=fr[marks[k][1]])
        # Kết quả là 1 mà sai thì có thể bé nói dở ("bằng một… phần hai"), nên chỉ ghi nhận khi đúng
        if verify(claim) is True or all(marks[n][1] < count for n in (i, j, k)):
            add(claim, first, last + 1, negated)
    for i, j in _conversions(sentence, marks, v):
        claim = Claim("compare", fr[marks[i][1]], "=", fr[marks[j][1]])
        # "đổi 1/2 thành 1/3 đi" là đổi ví dụ khác, không phải bé bảo hai phân số bằng nhau
        if verify(claim) is True or v.den_talk.search(sentence):
            add(claim, marks[i][0], marks[j][0] + 1)

    marks = [(pos, i) for pos, i in marks if i < count]

    def after_stray_word(n: int) -> bool:
        m = v.stray.fullmatch(sentence[marks[n - 1][0] + 1 : marks[n][0]]) if n else None
        return bool(m) and m.group(1) not in v.connectors

    for n, ((pos_a, a), (pos_b, b)) in enumerate(pairwise(marks)):
        if a in operands or b in operands:
            continue  # số hạng của phép tính không phải một vế so sánh
        between, before, after = sentence[pos_a + 1 : pos_b], sentence[:pos_a], sentence[pos_b + 1 :]
        end = pos_b + 1
        if a in parsed.shaded and v.shade_target.fullmatch(between):
            add(Claim("shade", fr[a], target=fr[b]), pos_a, end)
        elif b in parsed.shaded and v.shade_target.fullmatch(between):
            add(Claim("shade", fr[b], target=fr[a]), pos_a, end)
        elif m := v.pair.fullmatch(between):
            claim = Claim("compare", fr[a], _op(m.group(2)), fr[b])
            if verify(claim) is True or not after_stray_word(n):
                add(claim, pos_a, end, bool(m.group(1)))
        elif v.reduce_mid.fullmatch(between) or (v.reduce_pre.search(before) and v.gives.fullmatch(between)):
            add(Claim("reduce_full" if full else "reduce_step", fr[a], right=fr[b]), pos_a, end)
        elif v.conj.fullmatch(between) and (m := v.after_equal.match(after)):
            add(Claim("compare", fr[a], "=", fr[b]), pos_a, end + m.end(), bool(m.group(1)))
        elif v.scale.search(sentence[:pos_b]) and not v.has_order.search(between) and v.scale_mid.fullmatch(between):
            claim = Claim("compare", fr[a], "=", fr[b])
            # "1/4 nhân 2 bằng 2/4" là phép tính đúng, không phải "chỉ nhân tử số"
            if verify(claim) is True or v.names_a_side.search(sentence[:pos_b]):
                add(claim, pos_a, end)

    # "giữa 1/3 và 1/2 thì 1/2 lớn hơn": vế phải được hiểu ngầm
    values = {(fr[i].num, fr[i].den) for _, i in marks}
    if not out and len(values) == 2 and not v.or_side.search(sentence):
        for pos, i in marks:
            m = v.after_op.match(sentence, pos + 1)
            if m and not v.or_op.match(sentence, m.end()):
                other = next(fr[j] for _, j in marks if (fr[j].num, fr[j].den) != (fr[i].num, fr[i].den))
                add(Claim("compare", fr[i], _op(m.group(2)), other), pos, m.end(), bool(m.group(1)))
                break

    for pos, i in marks:
        if m := v.irreducible.match(sentence, pos + 1):
            if not any(c.kind.startswith("reduce") and c.right == fr[i] for c in out):
                add(Claim("irreducible", fr[i]), pos, m.end(), bool(m.group(1)))
        elif m := v.no_more.match(sentence, pos + 1):
            add(Claim("irreducible", fr[i]), pos, m.end())
        elif i in parsed.shaded and not any(c.kind == "shade" and c.left == fr[i] for c in out):
            add(Claim("shade", fr[i]), pos, pos + 1)
    return out


def _operations(
    sentence: str, marks: list[tuple[int, int]], v: _Vocab
) -> tuple[list[tuple[str, int, int, int, bool]], set[int]]:
    """Phép cộng, trừ hai phân số có nêu kết quả: (kind, số thứ nhất, số thứ hai, kết quả, bị phủ định), theo vị trí
    trong `marks`; kèm mọi phân số đang là số hạng. "1/2 + 1/4 = 2/4 + 1/4 = 3/4" cho hai phép tính cùng kết quả 3/4.
    Phép tính có từ ba số hạng hoặc lẫn số tự nhiên khác 1 thì bỏ qua."""
    gaps = [sentence[a + 1 : b] for (a, _), (b, _) in pairwise(marks)]
    ops: list[str | None] = []
    for i, gap in enumerate(gaps):
        before = sentence[: marks[i][0]]
        paired = v.with_.fullmatch(gap)
        if v.plus.fullmatch(gap) or (
            paired and (v.sum_of.search(before) or (i + 1 < len(gaps) and v.together.match(gaps[i + 1])))
        ):
            ops.append("add")
        elif v.minus.fullmatch(gap) or (paired and v.minus_of.search(before)):
            ops.append("sub")
        else:
            ops.append(None)
    results = [None if op else _equals(gap, v) for op, gap in zip(ops, gaps, strict=True)]
    operands = {marks[k][1] for i, op in enumerate(ops) if op for k in (i, i + 1)}
    alone = [k for k in range(len(marks)) if not (k and ops[k - 1]) and not (k < len(ops) and ops[k])]

    out = []
    for i, op in enumerate(ops):
        if op is None or (i and ops[i - 1]) or (i + 1 < len(ops) and ops[i + 1]):
            continue
        if v.operand_before.search(sentence[: marks[i][0]]) and not v.sum_of.search(sentence[: marks[i][0]]):
            continue
        k = i + 1  # đi qua các dấu bằng tới phân số đầu tiên đứng một mình
        while k < len(results) and results[k] and k + 1 not in alone:
            k += 2
        if k < len(results) and results[k]:
            out.append((op, i, i + 1, k + 1, results[k] == "≠"))
        elif i and results[i - 1] and i - 1 in alone:  # "3/5 = 1/5 + 2/5"
            out.append((op, i, i + 1, i - 1, results[i - 1] == "≠"))
    return out, operands


_WORD = re.compile(r"[^\W\d_]+|->|[^\w\s]")


def _equals(gap: str, v: _Vocab, extra: frozenset[str] | set[str] = frozenset()) -> str | None:
    """Đoạn nối hai phân số chỉ gồm từ dẫn tới kết quả ("thì được", "có kết quả là"): "=", bị phủ định thì "≠"."""
    words = set(_WORD.findall(gap))
    if not (words & v.gives_words or v.is_not.search(gap)) or words - v.joiners - extra:
        return None
    return "≠" if words & v.negations else "="


def _conversions(sentence: str, marks: list[tuple[int, int]], v: _Vocab) -> list[tuple[int, int]]:
    """Cặp (phân số cũ, phân số mới) khi bé quy đồng."""
    gaps = [sentence[a + 1 : b] for (a, _), (b, _) in pairwise(marks)]

    def turned(first: int, i: int) -> bool:
        said = v.turn_before.search(sentence[: marks[first][0]]) or set(_WORD.findall(gaps[i])) & v.turn_words
        return bool(said) and _equals(gaps[i], v, v.turn_words) == "="

    out = []
    for i in range(len(gaps)):
        if i and v.with_.fullmatch(gaps[i - 1]):  # "1/2 và 1/3 thành 3/6 và 2/6": ghép theo thứ tự
            if turned(i - 1, i) and i + 1 < len(gaps) and v.with_.fullmatch(gaps[i + 1]):
                out += [(i - 1, i + 1), (i, i + 2)]
        elif turned(i, i):
            out.append((i, i + 1))
    return out


def _stance(sentence: str, start: int, end: int, v: _Vocab) -> Stance | None:
    """None: câu hiểu được cả hai cách (khẳng định, hoặc nhắc lại để bác)."""
    before, after = sentence[:start], sentence[end:]
    cuts = [m.end() for m in v.clause.finditer(before)]
    near = before[cuts[-1] :] if cuts else before
    if v.two_ways.match(after) or (v.maybe_deny_before.search(near) and not v.not_at_all.match(after)):
        return None
    asks = v.or_op.match(after) or (v.question_after.search(after.rstrip(" .!?…")) and not v.clause.search(after))
    if v.deny_after.match(after):
        return Stance.QUESTION if asks else Stance.DENIED  # "1/2 lớn hơn 1/3 là sai hả Bơ?"
    if v.affirm_after.match(after):
        return Stance.ASSERTED
    if v.deny_before.search(near) and not v.only_now.search(sentence[start:end]):  # "không phải, 1/3 mới lớn hơn 1/2"
        return Stance.DENIED
    if v.how_could.match(after) and (v.question_before.search(near) or v.how_before.search(before)):
        return Stance.DENIED
    if asks or after.rstrip(" .!…").endswith("?") or v.question_before.search(near):
        return Stance.QUESTION
    if v.hypothetical.search(near) and not v.rule_then.search(near):
        return Stance.HYPOTHETICAL
    if v.quote_before.search(near):
        return Stance.QUOTED
    return Stance.ASSERTED


def reading_of(shape: tuple[int, int], text: str) -> Claim | None:
    """Bé vừa tô `shape` = (số phần tô, tổng số phần) rồi nói đúng một phân số: đó là lời đọc cho hình.
    Câu hỏi hay câu phủ định ("không phải 4/3 đâu") thì không phải lời đọc."""
    parsed = _parse(text)
    if len(parsed.fractions) != 1:
        return None
    sentence = next(m.group() for m in _SENTENCE.finditer(parsed.marked) if _MARK in m.group())
    at = sentence.index(_MARK)
    if _stance(sentence, at, at + 1, parsed.vocab) is not Stance.ASSERTED or parsed.vocab.not_at_all.match(sentence, at + 1):
        return None
    return Claim("shade", RawFraction(*shape), target=parsed.fractions[0])


def same_topic(claims: Iterable[Claim], reference: Iterable[Claim]) -> list[Claim]:
    """Các mệnh đề của bé nói về cùng chuyện với mệnh đề tham chiếu (vd câu Bơ cố ý nói sai): cùng loại; hoặc cùng cặp
    phân số ("3/6 bằng 1/2" đáp lại "3/6 lớn hơn 1/2"); hoặc cho biết một phân số đó bằng phân số nào khác
    ("2/3 bằng 6/9" đáp lại "2/3 bằng 2/9")."""
    reference = list(reference)
    values = {v for c in reference if c.number for v in c.number.sides}
    kinds = {claim_kind(c) for c in reference} - {"equal"}  # "1/2 bằng 2/4" không nói gì về câu "2/3 bằng 2/9"

    def pair(claim: Claim) -> set[str]:
        return {str(claim.left), str(claim.right)} if claim.kind == "compare" else set()

    def related(claim: Claim) -> bool:
        if claim.number:  # "7 × 8 = 56" đáp lại "7 × 8 = 54": cùng nói về một giá trị
            return bool(values & set(claim.number.sides))
        ours = pair(claim)
        return any(ours and (ours == pair(c) or (claim.op == c.op == "=" and ours & pair(c))) for c in reference)

    return [c for c in claims if (claim_kind(c) in kinds and not c.number) or related(c)]
