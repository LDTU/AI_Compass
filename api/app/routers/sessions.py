from __future__ import annotations

import json
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import ValidationError
from sqlalchemy import select
from sse_starlette import EventSourceResponse
from starlette.datastructures import UploadFile

from app.core.errors import ApiError
from app.models import LearningSession
from app.routers.deps import AnyUser, App, Student
from app.routers.schemas import EndBody, EventBody, MemoryBody, SessionBody, TurnBody, VerifyBody
from app.services import progress, sessions, turns, views
from app.services.access import lesson_owners, require_guardian
from app.services.classes import assigned_lessons
from app.services.state import load_memory

router = APIRouter()
AUDIO_MIMES = ("audio/webm", "audio/mp4", "audio/ogg", "audio/mpeg", "audio/wav", "audio/aac")


@router.get("/topics")
async def topics(app: App, who: AnyUser, grade: int | None = None):
    memory, passed = {}, set()
    async with app.sessionmaker() as db:
        owners = await lesson_owners(db, who.user_id, who.role)
        assigned = await assigned_lessons(db, who.user_id, who.role)
        if who.role == "student":
            query = select(LearningSession.ai_student_id).where(LearningSession.student_id == who.user_id).limit(1)
            if ai_id := await db.scalar(query):
                memory = await load_memory(db, ai_id)
                passed = await progress.passed_concepts(db, who.user_id)

    def concept(c):
        row = {"code": c.code, "name": c.name, "order": c.order_index, "available": True}
        if who.role == "student":
            row["practice_level"] = views.practice_level(c, memory)
            row["passed"] = c.id in passed
        return row

    return {
        "bo_level": progress.bo_level(passed) if who.role == "student" else None,
        "assigned": assigned,
        "topics": [
            {
                "code": t.code,
                "name": t.name,
                "textbook_series": t.textbook_series,
                "content_version": t.content_version,
                "grade": t.grade,
                "is_draft": t.is_draft,
                "from_teacher": t.owner_id is not None,
                "concepts": [concept(c) for c in t.concepts],
            }
            for t in await app.content.topics(grade, owners)
        ],
    }


@router.post("/sessions", status_code=201)
async def create(body: SessionBody, app: App, who: Student, response: Response):
    app.limiter.hit(f"session:{who.user_id}", 20)
    result, created = await sessions.create(
        app, who.user_id, body.concept_code, body.input_mode, body.class_invite_code, body.replace_paused, body.demo,
        body.demo_from,
    )  # fmt: skip
    if not created:
        response.status_code = 200
    return result


@router.get("/sessions/{session_id}")
async def get(session_id: UUID, app: App, who: Student):
    return await sessions.get(app, who.user_id, session_id)


@router.post("/sessions/{session_id}/turn")
async def turn(session_id: UUID, request: Request, app: App, who: Student):
    app.limiter.hit(f"turn:{session_id}", 40)
    data = await _read_turn(request)
    stream = await turns.open_turn(app, who.user_id, session_id, data)

    async def events() -> AsyncIterator[dict[str, str]]:
        async for name, payload in stream:
            yield {"event": name, "data": json.dumps(payload, ensure_ascii=False)}

    return EventSourceResponse(events(), ping=5, headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


async def _read_turn(request: Request) -> turns.TurnInput:
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        try:
            body = TurnBody.model_validate_json(await request.body())
        except ValidationError as exc:
            fields = [{"field": ".".join(map(str, e["loc"])), "reason": e["type"]} for e in exc.errors()]
            raise ApiError("VALIDATION_ERROR", {"fields": fields}) from exc
        widget = (body.widget.shaded, body.widget.parts) if body.widget else None
        tiles = {"ku_code": body.tiles.ku_code, "pick": dict(body.tiles.pick)} if body.tiles else {}
        return turns.TurnInput(
            body.client_turn_id, body.kind, body.text, widget, choice=body.choice, step=body.mark, **tiles
        )

    # Chặn theo Content-Length trước khi đọc: phần dưới 1MB luôn nằm trong RAM, không bao giờ ghi ra đĩa (P6)
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > turns.MAX_AUDIO_BYTES:
        raise ApiError("CLIP_TOO_LARGE")
    async with request.form(max_files=1, max_fields=4) as form:
        audio = form.get("audio")
        try:
            client_turn_id = UUID(str(form.get("client_turn_id")))
            duration_ms = int(str(form.get("duration_ms")))
        except ValueError as exc:
            raise ApiError("VALIDATION_ERROR") from exc
        if not isinstance(audio, UploadFile) or not (audio.content_type or "").startswith(AUDIO_MIMES):
            raise ApiError("VALIDATION_ERROR", {"field": "audio"})
        if duration_ms < turns.MIN_AUDIO_MS:
            raise ApiError("CLIP_TOO_SHORT")
        if duration_ms > turns.MAX_AUDIO_MS:
            raise ApiError("CLIP_TOO_LARGE")
        blob = await audio.read()
        return turns.TurnInput(
            client_turn_id, "utterance", audio=blob, mime=audio.content_type or "", duration_ms=duration_ms
        )


@router.post("/sessions/{session_id}/event")
async def event(session_id: UUID, body: EventBody, app: App, who: Student):
    app.limiter.hit(f"event:{session_id}", 30)
    return await sessions.handle_event(app, who.user_id, session_id, body.event)


@router.get("/sessions/{session_id}/voice/{line}")
async def voice(session_id: UUID, line: str, app: App, who: Student):
    app.limiter.hit(f"voice:{session_id}", 30)
    audio = await sessions.read_aloud(app, who.user_id, session_id, line)
    headers = {"Cache-Control": "no-store"}
    return Response(audio, media_type="audio/mpeg", headers=headers) if audio else Response(status_code=204)


@router.patch("/sessions/{session_id}/memory/{ku_ref}")
async def patch_memory(session_id: UUID, ku_ref: str, body: MemoryBody, app: App, who: Student):
    app.limiter.hit(f"event:{session_id}", 30)
    return await sessions.forget(app, who.user_id, session_id, ku_ref)


@router.post("/sessions/{session_id}/guide/{ku_code}")
async def guide(session_id: UUID, ku_code: str, app: App, who: Student):
    app.limiter.hit(f"event:{session_id}", 30)
    return await sessions.open_guide(app, who.user_id, session_id, ku_code)


@router.post("/sessions/{session_id}/retake")
async def retake(session_id: UUID, app: App, who: Student):
    app.limiter.hit(f"event:{session_id}", 30)
    return await sessions.retake(app, who.user_id, session_id)


@router.post("/sessions/{session_id}/quiz")
async def quiz(session_id: UUID, app: App, who: Student):
    app.limiter.hit(f"event:{session_id}", 30)
    return await sessions.open_quiz(app, who.user_id, session_id)


@router.post("/sessions/{session_id}/quiz/{item_ref}/verify")
async def verify(session_id: UUID, item_ref: str, body: VerifyBody, app: App, who: Student):
    app.limiter.hit(f"event:{session_id}", 30)
    return await sessions.verify(app, who.user_id, session_id, item_ref, body.signal)


@router.post("/sessions/{session_id}/end", status_code=202)
async def end(session_id: UUID, body: EndBody, app: App, who: AnyUser):
    student_id = who.user_id
    if who.role == "parent":
        async with app.sessionmaker() as db:
            row = await db.get(LearningSession, session_id)
            if row is None:
                raise ApiError("NOT_FOUND")
            await require_guardian(db, who.user_id, row.student_id)
            student_id = row.student_id
    elif who.role != "student":
        raise ApiError("FORBIDDEN_ROLE")
    return await sessions.end(app, session_id, student_id, body.reason, body.quiz_item_id)
