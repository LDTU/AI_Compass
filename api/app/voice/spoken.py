"""Chữ trên màn → lời đọc: phân số, dấu phép tính và số thành chữ. Luật tất định, không gọi LLM."""

from __future__ import annotations

import re
import unicodedata

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_SIGNS = {
    "≥": "lớn hơn hoặc bằng", "≤": "bé hơn hoặc bằng", "≠": "khác", "=": "bằng", ">": "lớn hơn", "<": "bé hơn",
    "+": "cộng", "−": "trừ", "×": "nhân", "÷": "chia", "%": "phần trăm",
}  # fmt: skip
# Từ không có trong bảng âm tiết: viết lại bằng âm tiết tiếng Việt
_WORDS = {"ai": "ây ai", "hmm": "hừm", "pizza": "pi da"}
_FOREIGN = re.compile(r"\b(?:AI|(?i:hmm|pizza))\b")  # "ai" viết thường là "ai đó"
_FRACTION = re.compile(r"(?<![\d/])(\d{1,3})\s*/\s*(\d{1,3})(?![\d/])")
_HOTLINE = re.compile(r"\b11[1-5]\b")


def number(n: int) -> str:
    if n < 10:
        return _DIGITS[n]
    if n < 20:
        return "mười" + {10: "", 15: " lăm"}.get(n, f" {_DIGITS[n % 10]}")
    if n < 100:
        tens, one = divmod(n, 10)
        return f"{_DIGITS[tens]} mươi" + {0: "", 1: " mốt", 4: " tư", 5: " lăm"}.get(one, f" {_DIGITS[one]}")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        tail = "" if not rest else f" linh {_DIGITS[rest]}" if rest < 10 else f" {number(rest)}"
        return f"{_DIGITS[hundreds]} trăm{tail}"
    return digits(str(n))


def digits(text: str) -> str:
    return " ".join(_DIGITS[int(c)] for c in text)


def spoken(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    # "cả 2 và 3 đều nhân với 3": đọc trơn thì lẫn với "cả hai"
    t = re.sub(r"(?i)\b(cả) (\d+) (và|với) (\d+)\b(?!\s*/)", r"\1 số \2 \3 số \4", t)
    t = re.sub(r"(?<=\d)\s+[-–]\s+(?=\d)", " − ", t)
    t = re.sub(r"(\d/\d+)\s*[-–]\s*(?=\d+/\d)", r"\1 − ", t)  # "3/4-1/4": bé gõ liền
    t = _FRACTION.sub(lambda m: f"{number(int(m[1]))} phần {'tư' if m[2] == '4' else number(int(m[2]))}", t)
    t = _HOTLINE.sub(lambda m: digits(m[0]), t)
    for sign, word in _SIGNS.items():
        t = t.replace(sign, f" {word} ")
    t = re.sub(r"\d+", lambda m: f" {number(int(m[0]))} ", t)
    t = _FOREIGN.sub(lambda m: _WORDS[m[0].lower()], t)
    t = re.sub(r"\s*[–—]\s*", ", ", t)
    t = re.sub(r"[\"“”'‘’()\[\]*_]", " ", t)
    return re.sub(r"\s+([,.!?:;…])", r"\1", re.sub(r"\s+", " ", t)).strip()
