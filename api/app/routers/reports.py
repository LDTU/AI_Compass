from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.core.cost_logger import voice_row
from app.core.errors import ApiError
from app.models import LearningSession, Report
from app.reporting.voice_note import render_script
from app.routers.deps import App, Parent
from app.services.access import require_guardian

router = APIRouter()
DISCLAIMER = "Tín hiệu luyện tập theo khái niệm từ phiên học ngắn, không phải điểm số hay đánh giá thành thạo."
# Lúc bé học, không phải lúc viết báo cáo (buổi nghỉ dở 24 giờ sau mới có báo cáo). Không dùng riêng `started_at`:
# mốc đó bị dời khi bé nghỉ giữa chừng.
STUDIED_AT = func.coalesce(LearningSession.last_turn_at, LearningSession.started_at)
WITH_DATE = select(Report, STUDIED_AT).join(LearningSession, LearningSession.id == Report.session_id)
NEWEST = (STUDIED_AT.desc(), Report.created_at.desc())


def _view(app, report: Report, studied_at: datetime) -> dict:
    ready = report.status in ("ready", "partial")
    return {
        "report_id": str(report.id),
        "session_id": str(report.session_id),
        "status": report.status,
        "created_at": report.created_at.isoformat(),
        "studied_at": studied_at.isoformat(),
        "content": report.content_json if ready else None,
        "voice_note_available": ready and app.settings.voice_note_enabled,
        "disclaimer": DISCLAIMER,
    }


@router.get("/students/{student_id}/report")
async def latest(student_id: UUID, app: App, who: Parent, response: Response, session_id: UUID | None = None):
    async with app.sessionmaker() as db:
        await require_guardian(db, who.user_id, student_id)
        query = WITH_DATE.where(Report.student_id == student_id)
        if session_id:
            query = query.where(Report.session_id == session_id)
        row = (await db.execute(query.order_by(*NEWEST).limit(1))).first()
    if row is None:
        raise ApiError("NOT_FOUND")
    report, studied_at = row
    if report.status in ("queued", "processing"):
        response.status_code = 202
        response.headers["Retry-After"] = "5"
    return _view(app, report, studied_at)


@router.get("/students/{student_id}/reports")
async def history(student_id: UUID, app: App, who: Parent):
    async with app.sessionmaker() as db:
        await require_guardian(db, who.user_id, student_id)
        rows = await db.execute(
            WITH_DATE.where(Report.student_id == student_id, Report.status.in_(["ready", "partial"]))
            .order_by(*NEWEST)
            .limit(30)
        )
        return {"reports": [_view(app, r, studied_at) for r, studied_at in rows]}


@router.post("/reports/{report_id}/voice-note")
async def voice_note(report_id: UUID, app: App, who: Parent):
    if not app.settings.voice_note_enabled:
        raise ApiError("FEATURE_DISABLED")
    async with app.sessionmaker() as db:
        report = await db.get(Report, report_id)
        if report is None:
            raise ApiError("NOT_FOUND")
        await require_guardian(db, who.user_id, report.student_id)
    if report.status not in ("ready", "partial"):
        raise ApiError("INVALID_PHASE")
    app.limiter.hit(f"voicenote:{report_id}", 5, 86_400)
    text, seconds = render_script(report.content_json)
    async with app.sessionmaker.begin() as db:
        row = voice_row(app.settings, "tts", app.voice.name, chars=len(text))
        row.session_id, row.family_id = report.session_id, who.user_id
        db.add(row)
    headers = {
        "Cache-Control": "no-store",
        "X-Voice-Note-Template": "voicenote-v1",
        "X-Estimated-Duration-Seconds": str(seconds),
    }
    return StreamingResponse(
        app.voice.synthesize_stream(text, app.settings.voice_id), media_type="audio/mpeg", headers=headers
    )
