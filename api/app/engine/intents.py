"""Ý định nhận ra được bằng luật, không cần LLM.

Analyzer của lượt TEACHING thường chạy nền (nhật ký D1), nên kết quả về sau khi Bơ đã trả lời. Những ý
định phải phản hồi ngay trong lượt (xin giải hộ, bí bài, nói Bơ sai, đồng ý với Bơ) vì thế được nhận
bằng luật tại đây; Analyzer chỉ bổ sung.
"""

from __future__ import annotations

import re

from app.engine.math_check import strip_accents

_RULES = [
    (
        "ask_help",
        r"\b(?:giải|làm|tính|trả lời)\s+(?:bài\s+(?:này\s+)?)?(?:hộ|giúp|dùm|giùm)\b"
        r"|\bđáp án (?:là (?:gì|mấy|bao nhiêu|sao|cái nào|câu nào)|của|đi)\b"
        r"|\bcho (?:con|em|mình|tớ) (?:xin )?(?:đáp án|gợi ý)\b|\bgợi ý (?:đi|cho|giúp)\b"
        r"|\b(?:con|em|mình|tớ)\s+(?:chưa|không|hông|ko|k)\s+(?:biết|hiểu|nhớ)\b"
        r"|^\s*(?:không|hông|ko)\s+biết\b|\bbí rồi\b|\bkhó quá\b|\bquên (?:mất )?rồi\b",
    ),
    (
        "catch_error",
        r"\bbơ\b(?![^.?!]*\b(?:không|đâu có|chẳng|chả) (?:có |bị )?(?:sai|nhầm))[^.?!]*\b(?:sai|nhầm|lộn)\b"
        r"|^\s*(?:sai|nhầm|(?:không|hông|hổng|ko)\s+(?:phải|đúng)|chưa đúng)\b|\bsai rồi\b|\bnhầm rồi\b",
    ),
    (
        "agree_bo",
        r"^\s*(?:ừ|ừm|vâng|dạ|đúng|đúng rồi|phải|chuẩn|chính xác|ok|oke)(?:\s+(?:rồi|đó|vậy|bơ|đấy|thế|ạ|nha))*\s*[.!]*\s*$"
        r"|\bbơ (?:nói |làm )?đúng\b|\bbơ (?:nói |làm )?(?:không|đâu có|chẳng|chả) (?:có |bị )?(?:sai|nhầm)\b",
    ),
]
_ACCENTED = [(name, re.compile(rx, re.I)) for name, rx in _RULES]
_PLAIN = [(name, re.compile(strip_accents(rx), re.I)) for name, rx in _RULES]
_REASON = re.compile(r"\b(?:vì|do|tại|bởi|nghĩa là|tức là)\b(?:\s+\S+){3,}", re.I)
_REASON_PLAIN = re.compile(strip_accents(_REASON.pattern), re.I)


def local_intent(text: str) -> str | None:
    rules = _PLAIN if strip_accents(text) == text else _ACCENTED
    return next((name for name, rx in rules if rx.search(text)), None)


def gives_reason(text: str) -> bool:
    """Có nêu lý do (từ nối + ít nhất 3 từ) hay chỉ nói 'sai rồi'."""
    return bool((_REASON_PLAIN if strip_accents(text) == text else _REASON).search(text))
