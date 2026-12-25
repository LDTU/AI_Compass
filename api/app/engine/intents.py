"""Ý định nhận ra được bằng luật, không cần LLM.

Analyzer của lượt TEACHING thường chạy nền (nhật ký D1), nên kết quả về sau khi Bơ đã trả lời. Những ý
định phải phản hồi ngay trong lượt (xin giải hộ, bí bài, nói Bơ sai, đồng ý với Bơ) vì thế được nhận
bằng luật tại đây; Analyzer chỉ bổ sung.
"""

from __future__ import annotations

import re

from app.engine.math_check import child_is_right, extract_claims, strip_accents

_NO = r"(?:không|hông|hổng|hong|hem|ko|k)"
_ME = r"(?:con|em|mình|tớ|tui)"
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
        rf"\bbơ\b(?![^.?!]*\b(?:{_NO}|đâu có|chẳng|chả) (?:có |bị )?(?:sai|nhầm))"
        r"[^.?!]*\b(?:sai|nhầm|lộn(?!\s+(?:hơn|thì)))\b"
        rf"|^\s*(?:sai|nhầm|{_NO}\s+(?:phải|đúng)|chưa đúng)\b|\bsai rồi\b|\bnhầm rồi\b",
    ),
    (
        "agree_bo",
        r"^\s*(?:ừ|ừm|vâng|dạ|đúng|đúng rồi|phải|chuẩn|chính xác|ok|oke)(?:\s+(?:rồi|đó|vậy|bơ|đấy|thế|ạ|nha))*\s*[.!]*\s*$"
        rf"|\bbơ (?:nói |làm )?đúng\b|\bbơ (?:nói |làm )?(?:{_NO}|đâu có|chẳng|chả) (?:có |bị )?(?:sai|nhầm)\b",
    ),
]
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
_REASON = r"\b(?:vì|do|tại|bởi|nghĩa là|tức là)\b(?:\s+\S+){3,}"


class _Rules:
    def __init__(self, fold: bool) -> None:
        def rx(pattern: str) -> re.Pattern[str]:
            return re.compile(strip_accents(pattern) if fold else pattern, re.I)

        self.intents = [(name, rx(pattern)) for name, pattern in _RULES]
        self.solve, self.stuck, self.reason = rx(_SOLVE), rx(_STUCK), rx(_REASON)
        self.teaching, self.asking = rx(_TEACHING), rx(_ASKING)


_ACCENTED, _PLAIN = _Rules(fold=False), _Rules(fold=True)


def _rules(text: str) -> _Rules:
    return _PLAIN if strip_accents(text) == text else _ACCENTED


def local_intent(text: str) -> str | None:
    r = _rules(text)
    if r.stuck.fullmatch(text):
        return "ask_help"
    for name, rx in r.intents:
        if rx.search(text) and not (name == "ask_help" and not wants_answer(text) and _is_teaching(text, r)):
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
