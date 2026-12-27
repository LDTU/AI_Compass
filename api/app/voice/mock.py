"""Giọng nói giả lập: `audio` là chữ UTF-8 có tiền tố `mock:`. Không sinh âm thanh, client chỉ hiện phụ đề."""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.voice.base import SttResult


class MockVoice:
    name = "mock"

    async def transcribe(self, audio: bytes, mime: str, duration_ms: int, lang: str = "vi-VN") -> SttResult:
        if audio.startswith(b"mock:"):
            return SttResult(audio[5:].decode("utf-8", "ignore"), 0.95, duration_ms)
        return SttResult("", 0.0, duration_ms)

    async def synthesize_stream(self, sentence: str, voice_id: str) -> AsyncIterator[bytes]:
        for chunk in ():
            yield chunk

    def voice_key(self, voice_id: str) -> str:
        return f"mock|{voice_id}"
