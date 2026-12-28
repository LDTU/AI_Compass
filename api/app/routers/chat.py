from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import ValidationError

from app.core.errors import ApiError
from app.routers.clips import read_clip
from app.routers.deps import App, Student
from app.routers.schemas import ChatBody
from app.services import chat

router = APIRouter()


@router.get("/chat")
async def open_chat(app: App, who: Student):
    app.limiter.hit(f"chat_open:{who.user_id}", 30)
    return await chat.open_chat(app, who.user_id)


@router.post("/chat/turn")
async def turn(request: Request, app: App, who: Student):
    app.limiter.hit(f"chat:{who.user_id}", 20)
    return await chat.say(app, who.user_id, await _read(request))


@router.post("/chat/leave")
async def leave(app: App, who: Student):
    app.limiter.hit(f"chat_open:{who.user_id}", 30)
    return await chat.leave(app, who.user_id)


@router.get("/chat/voice/{message_id}")
async def voice(message_id: UUID, app: App, who: Student):
    app.limiter.hit(f"chat_voice:{who.user_id}", 40)
    audio = await chat.read_message(app, who.user_id, message_id)
    if not audio:
        return Response(status_code=204)
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.delete("/chat/notes/{note_id}")
async def forget(note_id: UUID, app: App, who: Student):
    return await chat.forget(app, who.user_id, note_id)


async def _read(request: Request) -> chat.Saying:
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        try:
            body = ChatBody.model_validate_json(await request.body())
        except ValidationError as exc:
            fields = [{"field": ".".join(map(str, e["loc"])), "reason": e["type"]} for e in exc.errors()]
            raise ApiError("VALIDATION_ERROR", {"fields": fields}) from exc
        return chat.Saying(body.client_id, body.text, body.note_id)
    clip = await read_clip(request, "client_id")
    return chat.Saying(clip.id, audio=clip.audio, mime=clip.mime, duration_ms=clip.duration_ms)
