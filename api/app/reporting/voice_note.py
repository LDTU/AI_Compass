"""Lời thoại Voice Note 60 giây (P1): điền mẫu câu từ báo cáo, không LLM, không lưu file."""

from __future__ import annotations

import math
from typing import Any

SYLLABLES_PER_SECOND = 4.0
MAX_SECONDS = 60
_CHALLENGE = {
    "caught_and_explained": "Bơ cố ý nói sai một câu và con đã phát hiện, còn giải thích được vì sao.",
    "suspected_only": "Bơ cố ý nói sai một câu và con đã thấy nghi ngờ.",
    "missed": "Bơ cố ý nói sai một câu, rồi hai bạn cùng xem lại điều đúng.",
}


def render_script(content: dict[str, Any]) -> tuple[str, int]:
    name = content["nickname"]
    lines = [
        f"Chào bố mẹ của {name}! Bơ là học trò của {name} đây ạ.",
        f"Hôm nay {name} dạy Bơ bài {content['concept']['name']} trong khoảng {content['duration_minutes']} phút.",
    ]
    strengths = [f"{s}." for s in content["strengths"]]
    tail = [_CHALLENGE.get(content["ai_check_skill"]["challenge"], "")]
    if content["needs_practice"]:
        tail.append(f"{content['needs_practice'][0]}.")
    tail.append(f"Đây là tín hiệu của buổi học hôm nay thôi ạ. Lần sau {name} dạy tiếp cho Bơ nha!")
    while True:
        text = " ".join(x for x in [*lines, *strengths, *tail] if x)
        seconds = math.ceil(len(text.split()) / SYLLABLES_PER_SECOND)  # tiếng Việt: mỗi từ cách nhau là một âm tiết
        if seconds <= MAX_SECONDS or not strengths:
            return text, seconds
        strengths.pop()
