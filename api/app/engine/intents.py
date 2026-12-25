"""Ý định nhận ra được bằng luật, không cần LLM.

Analyzer của lượt TEACHING thường chạy nền (nhật ký D1), nên kết quả về sau khi Bơ đã trả lời. Những ý
định phải phản hồi ngay trong lượt (xin giải hộ, bí bài, nói Bơ sai, đồng ý với Bơ) vì thế được nhận
bằng luật tại đây; Analyzer chỉ bổ sung.
"""

from __future__ import annotations

import re

from app.engine.math_check import SPELLINGS, child_is_right, extract_claims, spelling

_NO = r"(?:không|hông|hổng|hong|hem|ko|k)"
_ME = r"(?:con|em|mình|tớ|tui)"
_LEAD = r"(?:(?:dạ|vâng|ừ|ừm|ờ|à|ơ|ủa)[\s,]+)*"
_SOLVE = (  # bé nhờ Bơ làm thay. "Để con giải giúp Bơ" thì ngược lại
    r"\b(?:giải|làm|tính|trả lời)\s+(?:bài\s+(?:này\s+)?)?(?:hộ|giúp|dùm|giùm)\b(?!\s+bơ\b(?!\s+ơi))"
    r"|\bđáp án (?:là (?:gì|mấy|bao nhiêu|sao|cái nào|câu nào)|của|đi)\b"
    rf"|\bcho {_ME} (?:xin )?đáp án\b"
)
_RULES = [
    (
        "ask_help",
        rf"{_SOLVE}|\bcho {_ME} (?:xin )?gợi ý\b|\bgợi ý (?:đi|cho|giúp)\b|\b{_ME}\s+(?:chưa|{_NO})\s+(?:biết|hiểu|nhớ)\b"
        rf"|^\s*{_NO}\s+biết\b|\bbí rồi\b|\bkhó quá\b|\bquên (?:mất )?rồi\b",
    ),
    (  # gõ không dấu thì "lộn" trùng "lớn"
        "catch_error",
        rf"\bbơ\b(?![^.?!]*\b(?:{_NO}|đâu có|chẳng|chả) (?:có |bị )?(?:sai|nhầm)|[^.?!]*\bcó (?:sai|nhầm) (?:gì )?đâu)"
        r"[^.?!]*\b(?:sai|nhầm|trật|bậy|lộn(?!\s+(?:hơn|thì)))\b"
        rf"|^\s*{_LEAD}(?:sai|nhầm|trật|bậy|{_NO}\s+(?:phải|đúng)|chưa đúng)\b|\b(?:sai|nhầm|trật|bậy) rồi\b",
    ),
    (
        "agree_bo",
        rf"^\s*{_LEAD}(?:ừ|ừm|vâng|dạ|đúng|phải|chuẩn|chính xác|ok|oke)"
        r"(?:[\s,]+(?:rồi|đó|vậy|bơ|ơi|đấy|thế|ạ|nha|nhé|luôn|mà))*\s*[.!]*\s*$"
        rf"|\bbơ (?:nói |làm )?đúng\b(?!\s+(?:{_NO}|hay|đâu|chưa)\b)"
        rf"|\bbơ (?:nói |làm )?(?:{_NO}|đâu có|chẳng|chả) (?:có |bị )?(?:sai|nhầm)\b"
        r"|\bbơ (?:nói |làm )?có (?:sai|nhầm) (?:gì )?đâu\b",
    ),
]
# Chắc chắn là chê Bơ sai, khác với "không biết Bơ sai chỗ nào". Kèm "con chưa biết vì sao" thì vẫn là đã bắt được lỗi
_REJECT = (
    r"(?:(?<!biết )(?<!hiểu )(?<!biết là )\bbơ (?:(?:nói|làm|tính|bị|lại) )*(?:sai|nhầm|trật|bậy)"
    r"|\b(?:sai|nhầm|trật|bậy) rồi|^\s*(?:sai|nhầm|trật|bậy))\b"
    rf"(?!(?:\s+rồi)?\s+(?:{_NO}|hay|chưa|chỗ|ở|đâu|gì|sao|hả|à)\b)|^\s*{_LEAD}(?:{_NO}|chưa) đúng\b"
)
_OWN_SLIP = (
    r"\b(?:con|mình|tớ|tui) (?:(?:nói|làm|bị|dạy|tính|viết) )?(?:sai|nhầm)\b(?: rồi)?"  # "mình nhầm rồi": bé tự sửa mình
)
# Cả câu chỉ để nói là bí ("em chịu", "k biết luôn", "khó ghê"). Neo hai đầu, nên "mình chịu khó nghe con nói" không dính
_STUCK = (
    rf"\s*(?:(?:dạ|ờ|ừm|ơ|thôi|sao|trời ơi|bơ ơi)\s+)*(?:(?:câu|bài|phần|cái) (?:này|đó)\s+)?(?:{_ME}\s+)?(?:"
    r"chịu(?: thua)?|bó tay|bí(?: quá)?|quên(?: mất| hết)?|khó (?:quá|ghê|lắm|thế|vậy)|gợi ý"
    rf"|(?:{_NO}|chưa) (?:biết|hiểu|nhớ|học)(?: (?:gì|hết|nữa|(?:bài|câu|cái|phần)(?: (?:này|đó))?))*"
    rf"|(?:bơ )?(?:giúp|chỉ) {_ME})(?:\s+(?:luôn|rồi|thôi|với|đi|ạ|nha|nè|đâu|bơ|ơi))*[\s.!?…]*"
)
# Bé nói "con không biết" mà vẫn đang giảng: có lời giảng hoặc phép so sánh, và không hỏi lại
_TEACHING = (
    r"\bthì\b.*\b(?:lớn|bé|nhỏ|bằng|to|nhiều|ít|cộng|trừ|nhân|chia|giữ|quy đồng|so|xem|nhìn)\b|\bchia (?:đều|cả)\b"
    r"|\b(?:tử|mẫu)(?: số)? là\b|\bphải (?:chia|cộng|trừ|nhân|quy đồng)\b"
)
_ASKING = (
    r"\b(?:là (?:gì|sao|mấy)|làm (?:gì|sao)|(?:thế|như) nào|bao nhiêu|(?:cho|với|ra|số) mấy|biết (?:phải|nên|là))\b"
    r"|\bnào\b(?!.*\b(?:đó|ấy)\b)"
)
_REASON = (
    r"\b(?:vì|do|tại|bởi|nghĩa là|tức là)\b(?!\s+sao\b)(?:\s+\S+){3,}"
    # Lý do đứng trước: "1/3 có mẫu to hơn nên bé hơn". "1/3 bé hơn 1/2 nên Bơ sai" thì chưa có lý do
    r"|\b(?:mẫu|tử|chia|cắt|miếng|mỗi phần|nhiều phần|cùng|cộng|trừ|nhân|quy đồng|rút gọn)\b[^.?!]*"
    r"\bnên(?:\s+(?!bơ\b)\S+){0,5}?\s+(?:lớn|bé|nhỏ|to|nhiều|ít|bằng|so|cộng|trừ|giữ)\b"
)


class _Rules:
    def __init__(self, kind: str) -> None:
        def rx(pattern: str) -> re.Pattern[str]:
            return re.compile(SPELLINGS[kind](pattern), re.I)

        self.intents = [(name, rx(pattern)) for name, pattern in _RULES]
        self.solve, self.stuck, self.reject, self.own_slip = rx(_SOLVE), rx(_STUCK), rx(_REJECT), rx(_OWN_SLIP)
        self.reason = rx(_REASON if kind == "full" else _REASON.replace("do|", ""))  # không dấu thì "do" thường là "đó"
        self.teaching, self.asking = rx(_TEACHING), rx(_ASKING)


_BY_SPELLING = {kind: _Rules(kind) for kind in SPELLINGS}


def _rules(text: str) -> _Rules:
    return _BY_SPELLING[spelling(text)]


def local_intent(text: str) -> str | None:
    r = _rules(text)
    if r.stuck.fullmatch(text):
        return "ask_help"
    of_bo = r.own_slip.sub(" ", text)
    for name, rx in r.intents:
        if not rx.search(of_bo if name == "catch_error" else text):
            continue
        if name == "ask_help" and not wants_answer(text) and (r.reject.search(of_bo) or _is_teaching(text, r)):
            continue
        return name
    return None


def _is_teaching(text: str, r: _Rules) -> bool:
    states = any(child_is_right(c) is not None for c in extract_claims(text))
    return (states or bool(r.teaching.search(text))) and not r.asking.search(text)


def wants_answer(text: str) -> bool:
    """Bé nhờ giải hộ hay xin đáp án, khác với bé bí và cần gợi ý."""
    return bool(_rules(text).solve.search(text))


def gives_reason(text: str) -> bool:
    """Có nêu lý do (từ nối + ít nhất 3 từ) hay chỉ nói 'sai rồi'."""
    return bool(_rules(text).reason.search(text))
