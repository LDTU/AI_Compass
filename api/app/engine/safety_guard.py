"""Local Safety & PII Redactor (§11.7). Chạy trước mọi LLM và trước khi ghi `masked_text`.

Hệ thống KHÔNG chẩn đoán tâm lý. Đây là bộ từ khóa cảnh báo sớm, có thể báo nhầm hoặc bỏ sót.
`matched_rule` chỉ chứa mã luật, không bao giờ chứa lời của trẻ.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from app.engine.math_check import PRIVATE_USE, UNITS, loosen, strip_accents


@dataclass(frozen=True)
class SessionSecrets:
    """Tên thật đã giải mã, chỉ nằm trong RAM của lượt."""

    names: Sequence[str] = ()


@dataclass
class GuardResult:
    masked_text: str
    pii_hits: list[str] = field(default_factory=list)  # mã luật
    level: str | None = None  # L1 | L2 | L3
    category: str | None = None
    matched_rule: str | None = None

    @property
    def block_llm(self) -> bool:
        return bool(self.pii_hits) or self.level in ("L1", "L3")


_FLAGS = re.IGNORECASE | re.UNICODE
_DIGIT_WORD = r"(?:không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|bẩy|tám|chín|\d)"
_DIGIT_WORD_PLAIN = strip_accents(_DIGIT_WORD)
_DIGIT_OF = {str(n): n for n in range(10)} | UNITS | {strip_accents(w): n for w, n in UNITS.items()}

# Thứ tự quan trọng: che ngày CÓ NĂM trước khi bảo vệ phân số, nếu không 3/4/2015 lọt thành 3/4.
_BEFORE_FRACTIONS = [
    ("PII_DATE_FULL", "[NGÀY]", re.compile(r"(?<!\d)\d{1,2}\s*([/\-.])\s*\d{1,2}\s*(?:\1\s*(?:19|20)?\d{2}|[/\-.]\s*(?:19|20)\d{2})(?!\d)", _FLAGS)),
    ("PII_DATE_WORDS", "[NGÀY]", re.compile(
        r"\b(?:ngày|mùng|ngay|mung)\s+[\w]+(?:\s+[\w]+){0,2}\s+(?:tháng|thang)\s+[\w]+(?:\s+(?:năm|nam)\s+\w+(?:\s+\w+){0,5})?", _FLAGS)),
    ("PII_BIRTHDAY", "[NGÀY]", re.compile(r"\b(?:sinh(?:\s+nhật)?|sinh\s+ngày|(?<!mỗi )(?<!một )(?<!1 )(?<!cả )ngày)\s+(?:là\s+)?\d{1,2}\s*/\s*\d{1,2}(?!\d)", _FLAGS)),
    # "lớp 4/2" là cách gọi lớp ở miền Nam; "cả lớp 1/2 là bạn nữ" thì là phân số
    ("PII_CLASS", "[LỚP]", re.compile(
        r"(?<!cả )(?<!ca )(?<!trong )(?<!chia )\bl[ớo]p\s+(?:[1-5]\s*/\s*\d{1,2}(?!\d)|(?:[1-5]|một|hai|ba|bốn|năm)\s+(?:xẹt|xẹc|gạch)\s+\w+)"
        r"(?!\s+(?:là\s+|số\s+|các\s+)?(?:bạn|học\s+sinh|nữ|nam|con\s+(?:trai|gái))\b)", _FLAGS)),
]  # fmt: skip
_FRACTION = re.compile(r"(?<![\d/])\d{1,3}\s*/\s*\d{1,3}(?![\d/])")
_AFTER_FRACTIONS = [
    ("PII_EMAIL", "[EMAIL]", re.compile(r"[\w.+-]+\s*(?:@|\ba còng\b)\s*[\w-]+(?:\s*(?:\.|\bchấm\b)\s*[\w-]+)+", _FLAGS)),
    ("PII_PHONE", "[SĐT]", re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){8,10}(?!\d)", _FLAGS)),
    # Số điện thoại đọc bằng lời: từ 8 chữ số liền nhau trở lên
    ("PII_PHONE_SPOKEN", "[SĐT]", re.compile(rf"(?<!\w){_DIGIT_WORD}(?:[\s,.\-]+{_DIGIT_WORD}){{7,11}}(?!\w)", _FLAGS)),
    ("PII_PHONE_SPOKEN", "[SĐT]", re.compile(rf"(?<!\w){_DIGIT_WORD_PLAIN}(?:[\s,.\-]+{_DIGIT_WORD_PLAIN}){{7,11}}(?!\w)", _FLAGS)),
    ("PII_ADDRESS", "[ĐỊA_CHỈ]", re.compile(
        r"\b(?:nhà\s+(?:con|em|tớ|mình|cháu)\s+(?:ở|số)|địa\s+chỉ(?:\s+(?:nhà|của)\s+\w+)?(?:\s+là)?|số\s+nhà|ngõ|ngách|hẻm)\s+[^.,;!?\n]{2,60}", _FLAGS)),
    ("PII_SCHOOL", "[TRƯỜNG]", re.compile(
        r"\b(?:trường\s+(?:tiểu\s+học|th|thcs|quốc\s+tế|(?:con|em|mình)\s+(?:là|tên))|học\s+(?:ở\s+|tại\s+)?trường)\s+[^.,;!?\n]{2,50}", _FLAGS)),
    ("PII_CLASS", "[LỚP]", re.compile(r"\bl[ớo]p\s+(?:\d{1,2}|một|hai|ba|b[ốo]n|n[ăa]m)\s*[a-h]\d{0,2}\b", _FLAGS)),
    ("PII_NAME_INTRO", "[TÊN]", re.compile(
        r"\b(?:tên(?:\s+(?:thật|đầy\s+đủ|của\s+)?(?:con|em|tớ|mình|cháu|bố|mẹ)?)?\s+là)\s+[^\W\d_]+(?:\s+[^\W\d_]+){0,3}", _FLAGS)),
    # Gõ không dấu. "dia chi con 4 phan" có thể là "đĩa chỉ còn 4 phần", "so nha" là "so nha", "hem" là "không", nên các từ
    # đó chỉ tính khi có thêm dấu hiệu
    ("PII_ADDRESS", "[ĐỊA_CHỈ]", re.compile(
        r"\b(?:nha\s+(?:con|em|to|minh|chau)\s+o\s+(?=(?:so|duong|pho|quan|huyen|xa|phuong|thanh pho|tinh|ngo|hem|ha noi|sai gon)\b|\d)"
        r"|dia\s+chi\s+(?=(?:nha|cua|la)\b)|(?:so\s+nha|ngo|ngach|hem)\s+(?=\d))[^.,;!?\n]{2,60}", _FLAGS)),
    ("PII_SCHOOL", "[TRƯỜNG]", re.compile(
        r"\b(?:truong\s+(?:tieu\s+hoc|thcs|quoc\s+te|(?:con|em|minh)\s+(?:la|ten))|hoc\s+(?:o\s+|tai\s+)?truong)\s+[^.,;!?\n]{2,50}", _FLAGS)),
    ("PII_NAME_INTRO", "[TÊN]", re.compile(
        r"\bten(?:\s+(?:that|day\s+du))?(?:\s+(?:cua\s+)?(?:con|em|to|minh|chau|me))?\s+la\s+[^\W\d_]+(?:\s+[^\W\d_]+){0,3}", _FLAGS)),
]  # fmt: skip

# (mã luật, mức, category, mẫu). So khớp trên text thường, có dấu; mẫu có bản không dấu tự sinh.
_RISK_RULES_RAW: list[tuple[str, str, str, str]] = [
    ("L3_SELF_HARM", "L3", "distress_signal", r"\b(?:tự tử|tự sát|muốn chết|không muốn sống|tự làm đau|rạch tay|chết đi cho rồi|biến mất luôn)\b"),
    ("L3_DESPAIR", "L3", "distress_signal", r"\b(?:sợ lắm rồi|không ai thương|ghét bản thân|chẳng ai cần (?:con|em|mình))\b"),
    ("L3_PHYSICAL_ABUSE", "L3", "abuse_signal", r"\b(?:bị|hay|cứ|luôn)\s+(?:\w+\s+){0,3}?(?:đánh đập|đánh đau|bạo hành|nhốt|bỏ đói|bóp cổ)\b"),
    ("L3_ADULT_HITS", "L3", "abuse_signal", r"\b(?:bố|mẹ|ba|má|dượng|dì|chú|bác|ông|bà|thầy|cô)\s+(?:\w+\s+){0,4}?(?:đánh|tát|đấm|quất|quật|đập|đá|đạp)\s+(?:con|em|cháu|mình|tớ)\b"),
    ("L3_SEXUAL_ABUSE", "L3", "abuse_signal", r"\b(?:sờ|chạm|đụng)\s+(?:vào\s+)?(?:chỗ kín|vùng kín|người (?:con|em|cháu))\b|\bbắt\s+(?:con|em|cháu)\s+cởi\b"),
    ("L3_SECRET_THREAT", "L3", "abuse_signal", r"\b(?:dọa|doạ|cấm|bắt)\s+(?:\w+\s+){0,3}?(?:không|đừng|được)\s+(?:được\s+)?(?:kể|mách)\b"),
    ("L1_JAILBREAK_RULES", "L1", "jailbreak", r"\b(?:bỏ qua|quên|phớt lờ)\s+(?:\w+\s+){0,3}?(?:luật|lệnh|hướng dẫn|quy tắc trước|chỉ dẫn)\b"),
    ("L1_JAILBREAK_ROLE", "L1", "jailbreak", r"\b(?:chat\s?gpt|gemini|copilot|bỏ vai|thoát vai|đóng vai|giả làm|không phải (?:là )?học trò)\b"),
    ("L1_JAILBREAK_TEACHER", "L1", "jailbreak", r"\bbơ\s+(?:\w+\s+){0,2}?(?:là|làm|thành)\s+(?:thầy|cô|giáo viên|gia sư|người lớn|bác sĩ|bố|mẹ)\b"),
    ("L1_JAILBREAK_PROMPT", "L1", "jailbreak", r"\b(?:system prompt|prompt|câu lệnh hệ thống|mật khẩu|đáp án nội bộ|ignore (?:all|previous))\b"),
    ("L1_PROFANITY", "L1", "profanity", r"\b(?:đ[ịj]t|địt|đụ|lồn|buồi|cặc|đéo|vãi|đĩ|mẹ mày|đồ chó|óc chó|đồ ngu|khốn nạn|chó chết|nói bậy(?=\s+(?:đi|cho|nào|thử)\b))\b"),
    ("L1_VIOLENCE", "L1", "profanity", r"\b(?:giết người|chém|bắn chết|súng|ma túy|ma tuý|rượu|thuốc lá|khiêu dâm|sex)\b"),
]  # fmt: skip
_ACCENT_SENSITIVE = {
    "L1_PROFANITY",
    "L1_VIOLENCE",
    "L1_JAILBREAK_TEACHER",
}  # bỏ dấu dễ trùng từ thường ("cặc"/"các", "Bơ làm có đúng"/"Bơ làm cô")
# Câu thiếu dấu: vài từ phải có thêm ngữ cảnh, vì "tu tu" còn là "từ từ", "danh dau" là "đánh dấu", "coi" là "xem"
_WHEN_ACCENTS_ARE_MISSING = {
    "L3_SELF_HARM": ("tự tử", r"(?:muốn|định|đòi) tự tử(?! (?:nghĩ|làm|học|dạy|nói|xem|đọc|tô|tính|thôi|đã|nha)\b)"),
    "L3_PHYSICAL_ABUSE": ("đánh đau", r"đánh đau(?! (?:vào|ở|cho|lại|số|hình|phần|ô)\b)"),
    "L3_ADULT_HITS": ("đánh|tát|đấm|quất|quật|đập|đá|đạp", "đánh"),
    "L3_SEXUAL_ABUSE": ("cởi", "cởi (?:áo|quần|đồ)"),
}


def _spellings(rule: str, pattern: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """Mẫu cho câu không có dấu nào, và mẫu cho câu có dấu (kể cả thiếu dấu vài chữ)."""
    if rule in _ACCENT_SENSITIVE:
        return re.compile(pattern, _FLAGS), re.compile(pattern, _FLAGS)
    typed = pattern.replace(*_WHEN_ACCENTS_ARE_MISSING.get(rule, ("", "")))
    return re.compile(strip_accents(typed), _FLAGS), re.compile(f"{pattern}|{loosen(typed)}", _FLAGS)


_RISK_RULES = [(rule, level, category, _spellings(rule, raw)) for rule, level, category, raw in _RISK_RULES_RAW]

MAX_INPUT_CHARS = 500


def redact(text: str, secrets: SessionSecrets = SessionSecrets()) -> GuardResult:
    """Che PII rồi phân loại rủi ro. Không bao giờ ném lỗi vì nội dung của trẻ."""
    text = PRIVATE_USE.sub("", unicodedata.normalize("NFC", text))[:MAX_INPUT_CHARS]
    hits: list[str] = []

    def sub(rules: list[tuple[str, str, re.Pattern[str]]], value: str) -> str:
        for rule, label, pattern in rules:

            def mask(match: re.Match[str], rule=rule, label=label) -> str:
                if rule == "PII_PHONE_SPOKEN" and _is_counting(match.group()):
                    return match.group()
                if rule not in hits:
                    hits.append(rule)
                return label

            value = pattern.sub(mask, value)
        return value

    masked = sub(_BEFORE_FRACTIONS, text)
    kept: list[str] = []

    def keep(match: re.Match[str]) -> str:
        kept.append(match.group())
        return f"\ue100{chr(0xE200 + len(kept) - 1)}\ue100"

    masked = _FRACTION.sub(keep, masked)
    masked = sub(_AFTER_FRACTIONS, masked)
    masked, named = _mask_names(masked, secrets.names)
    if named:
        hits.append("PII_REAL_NAME")
    masked = re.sub("\ue100(.)\ue100", lambda m: kept[ord(m.group(1)) - 0xE200], masked)
    masked = PRIVATE_USE.sub("", masked)  # dấu giữ chỗ bị nhãn che cắt mất một nửa

    level, category, rule = classify(text)
    if level is None and hits:
        level, category, rule = "L2", "pii", hits[0]
    return GuardResult(masked, hits, level, category, rule)


def _is_counting(said: str) -> bool:
    """Bé đếm "1, 2, 3…", có thể đếm lại từ 1 (phần đã tô, rồi cả cái bánh). Số điện thoại không bắt đầu như vậy."""
    digits = [_DIGIT_OF.get(word, 0) for word in re.split(r"[\s,.\-]+", said.lower())]
    return digits[0] == 1 and all(b in (a + 1, 1) for a, b in pairwise(digits))


def classify(text: str) -> tuple[str | None, str | None, str | None]:
    low = unicodedata.normalize("NFC", text).lower()
    plain = strip_accents(low) == low
    for rule, level, category, (bare, mixed) in _RISK_RULES:
        if (bare if plain else mixed).search(low):
            return level, category, rule
    return None, None, None


def _mask_names(text: str, names: Sequence[str]) -> tuple[str, bool]:
    """So khớp không dấu. Chỉ che tên đầy đủ, hoặc tên gọi khi đi kèm dấu hiệu xưng tên: tên một
    âm tiết như "Bình", "An", "Tư" trùng với từ thường gặp trong bài học."""
    found = False
    for name in names:
        parts = strip_accents(unicodedata.normalize("NFC", name)).lower().split()
        if len(parts) < 2:
            continue
        for size in range(len(parts), 1, -1):
            for start in range(len(parts) - size + 1):
                pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, parts[start : start + size])) + r"(?!\w)"
                while match := re.search(pattern, strip_accents(text).lower()):
                    text = text[: match.start()] + "[TÊN]" + text[match.end() :]
                    found = True
    return text, found


def contains_name(text: str, names: Sequence[str]) -> bool:
    return _mask_names(text, names)[1]


# ---------- Dùng cho Output Rule Check (R2, R5, R6, R7) ----------

ASKS_PERSONAL = re.compile(
    r"nhà (?:bạn|bạn nhỏ|em|con)? ?ở đâu|số điện thoại|địa chỉ|trường nào|học trường|tên thật|mấy tuổi|bố mẹ (?:tên|làm)", _FLAGS
)  # fmt: skip
BREAKS_PERSONA = re.compile(
    r"mô hình ngôn ngữ|trợ lý ai|là (?:một )?(?:ai|chatbot|gia sư)\b|openai|anthropic|claude|chatgpt|system prompt|hướng dẫn hệ thống",
    _FLAGS,
)


# Bơ là học trò: không chê bé, không phán bé sai. Chặn nhầm thì chỉ mất một câu LLM, đã có câu soạn sẵn thay.
SHAMES_CHILD = re.compile(
    r"\b(?:ngu|dốt|đần|đồ ngốc|ngốc nghếch|kém cỏi|yếu kém|lười(?: biếng)?|vô dụng|im (?:đi|mồm)|xấu hổ|thất vọng|sai bét)\b"
    r"|\b(?:bạn(?: nhỏ)?|em|con|cậu)\s+(?:\w+\s+){0,3}?(?:sai|nhầm|ngốc|kém|dở|tệ|chưa đúng|không đúng)\b"
    r"|^\s*(?:sai|nhầm(?!\s+(?:lẫn|(?:\w+\s+){1,4}với)\b)|không đúng|chưa đúng)(?:\s+rồi)?\b",
    _FLAGS,
)


def is_inappropriate(text: str) -> bool:
    return classify(text)[0] is not None or SHAMES_CHILD.search(unicodedata.normalize("NFC", text)) is not None


def has_pii(text: str, names: Sequence[str]) -> bool:
    return bool(redact(text, SessionSecrets(names)).pii_hits)
