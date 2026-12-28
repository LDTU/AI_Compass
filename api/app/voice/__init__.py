"""Chọn nhà cung cấp giọng nói qua VOICE_PROVIDER."""

from __future__ import annotations

from pathlib import Path

from app.voice.base import SttResult, VoiceError, VoiceProvider, read_out
from app.voice.mock import MockVoice

__all__ = ["SttResult", "VoiceError", "VoiceProvider", "make_voice", "read_out"]


def make_voice(provider: str, models: Path, bo_voice_url: str = "") -> VoiceProvider:
    if provider == "mock":
        return MockVoice()
    if provider == "local":
        from app.voice.local import LocalVoice  # chỉ nạp thư viện âm thanh khi dùng tới

        return LocalVoice(models, bo_voice_url)
    # Zen và nhà cung cấp thương mại chờ kết quả Voice Spike (Q1). Viết adapter theo Protocol VoiceProvider
    # trong app/voice/<tên>.py rồi đăng ký ở đây; phần còn lại của hệ thống không đổi.
    raise RuntimeError(f"VOICE_PROVIDER={provider} chưa có adapter: chờ chốt Q1 sau Voice Spike")
