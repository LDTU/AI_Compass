from __future__ import annotations

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SttResult:
    text: str
    confidence: float  # 0..1; nhà cung cấp không trả thì adapter ghi 0.8
    audio_ms: int


class VoiceError(Exception):
    """Nhà cung cấp lỗi hoặc quá hạn. Lượt học chuyển sang câu soạn sẵn, không làm hỏng phiên."""


class VoiceProvider(Protocol):
    name: str

    async def transcribe(self, audio: bytes, mime: str, duration_ms: int, lang: str = "vi-VN") -> SttResult: ...

    def synthesize_stream(self, sentence: str, voice_id: str) -> AsyncIterator[bytes]: ...

    def voice_key(self, voice_id: str) -> str:
        """Đổi khi giọng nghe ra khác đi; build_stock_tts.py dùng nó để biết tiếng nào phải dựng lại."""
        ...


_QUOTED = re.compile(r":?\s*“[^”]*”")


async def read_out(voice: VoiceProvider, text: str, voice_id: str) -> bytes:
    """Cả câu thành một đoạn tiếng. Lời bé trích trong câu có từ không đọc được ("ok", tên riêng) thì bỏ phần trích:
    chữ vẫn đủ trên màn, và Bơ không im cả câu vì một từ."""
    shorter = _QUOTED.sub(" như vậy", text)
    for words in (text, shorter):
        try:
            return b"".join([chunk async for chunk in voice.synthesize_stream(words, voice_id)])
        except VoiceError:
            if words == shorter:
                raise
    return b""
