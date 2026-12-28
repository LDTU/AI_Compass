"""Đọc đoạn ghi âm bé gửi lên, dùng chung cho buổi học và trò chuyện."""

from __future__ import annotations

from typing import NamedTuple
from uuid import UUID

from fastapi import Request
from starlette.datastructures import UploadFile

from app.core.errors import ApiError
from app.services import turns

AUDIO_MIMES = ("audio/webm", "audio/mp4", "audio/ogg", "audio/mpeg", "audio/wav", "audio/aac")


class Clip(NamedTuple):
    id: UUID
    audio: bytes
    mime: str
    duration_ms: int


async def read_clip(request: Request, id_field: str) -> Clip:
    # Chặn theo Content-Length trước khi đọc: phần dưới 1MB luôn nằm trong RAM, không bao giờ ghi ra đĩa (P6)
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > turns.MAX_AUDIO_BYTES:
        raise ApiError("CLIP_TOO_LARGE")
    async with request.form(max_files=1, max_fields=4) as form:
        audio = form.get("audio")
        try:
            clip_id = UUID(str(form.get(id_field)))
            duration_ms = int(str(form.get("duration_ms")))
        except ValueError as exc:
            raise ApiError("VALIDATION_ERROR") from exc
        if not isinstance(audio, UploadFile) or not (audio.content_type or "").startswith(AUDIO_MIMES):
            raise ApiError("VALIDATION_ERROR", {"field": "audio"})
        if duration_ms < turns.MIN_AUDIO_MS:
            raise ApiError("CLIP_TOO_SHORT")
        if duration_ms > turns.MAX_AUDIO_MS:
            raise ApiError("CLIP_TOO_LARGE")
        return Clip(clip_id, await audio.read(), audio.content_type or "", duration_ms)
