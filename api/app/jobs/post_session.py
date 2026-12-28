"""Việc sau phiên: tạo báo cáo, dọn phiên bỏ dở. Chạy trong tiến trình API và quét bù khi khởi động."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core import logging as log
from app.engine.types import State, Step
from app.models import LearningSession, Report, SafetyEvent, Turn
from app.reporting.radar import session_radar
from app.reporting.reporter import TEMPLATE_VERSION, build_report
from app.services import analyzer_worker as worker
from app.services import documents, knowledge
from app.services.container import Container
from app.services.state import load_snapshot, now

OPEN_IDLE = timedelta(hours=2)
SWEEP_EVERY_S = 600
# Phiên trình diễn không có báo cáo (§21): bé chưa giảng gì mà báo cáo vẫn khen. Trừ khi có `distress_signal`: trẻ thật
# có thể bấm nhầm nút đó, và tín hiệu ấy phải tới phụ huynh
HAS_REPORT = or_(
    LearningSession.is_demo.is_(False),
    exists().where(
        SafetyEvent.session_id == LearningSession.id, SafetyEvent.level == "L3", SafetyEvent.category == "distress_signal"
    ),
)


async def create_report(app: Container, session_id: UUID) -> None:
    """Idempotent theo `reports.session_id`: gọi lại chỉ ghi đè bằng cùng nội dung."""
    from app.services.sessions import ai_lesson

    await worker.flush(app, session_id)
    await remember_lesson(app, session_id)
    async with app.sessionmaker.begin() as db:
        ended = (LearningSession.id == session_id, LearningSession.ended_at.is_not(None))
        s = await db.scalar(select(LearningSession).where(*ended, HAS_REPORT))
        if s is None:
            return
        stmt = insert(Report).values(
            student_id=s.student_id, session_id=s.id, template_version=TEMPLATE_VERSION, status="processing", content_json={}
        )
        await db.execute(stmt.on_conflict_do_nothing(index_elements=["session_id"]))
    try:
        async with app.sessionmaker.begin() as db:
            snap = await load_snapshot(db, app, await db.get_one(LearningSession, session_id))
            safety = list(await db.scalars(select(SafetyEvent).where(SafetyEvent.session_id == session_id)))
            report = (await db.scalars(select(Report).where(Report.session_id == session_id).with_for_update())).one()
            report.content_json = build_report(snap, ai_lesson(app, snap), safety, await session_radar(db, snap))
            report.status = "ready" if snap.session.end_reason == "completed" else "partial"
            for event in safety:
                if event.action_taken == "parent_notified" and event.notified_at is None:
                    event.notified_at = now()
            await _log_stock_ratio(db, session_id)
    except Exception:
        log.exception("report_failed", session_id=session_id)
        async with app.sessionmaker.begin() as db:
            report = (await db.scalars(select(Report).where(Report.session_id == session_id))).one()
            report.status = "failed"


async def remember_lesson(app: Container, session_id: UUID) -> None:
    """Chép phần vừa học vào kho tri thức để Bơ trả bài được lúc trò chuyện. Hỏng thì báo cáo vẫn phải ra: lần mở trò
    chuyện sau sẽ chép bù."""
    try:
        async with app.sessionmaker.begin() as db:
            s = await db.get_one(LearningSession, session_id)
            if not s.is_demo:
                await knowledge.sync_lessons(app, db, s.ai_student_id)
    except Exception:
        log.exception("remember_lesson_failed", session_id=session_id)


async def _log_stock_ratio(db, session_id: UUID) -> None:
    lines = (await db.scalars(select(Turn.stock_line_id).where(Turn.session_id == session_id, Turn.speaker != "kid"))).all()
    if lines:
        ratio = round(sum(x is not None for x in lines) / len(lines), 2)
        log.info("session_stock_ratio", session_id=session_id, ratio=ratio, lines=len(lines))


async def sweep(app: Container) -> None:
    """Đóng phiên bị bỏ dở, chấm nốt và tạo báo cáo còn thiếu."""
    await documents.sweep(app)
    async with app.sessionmaker.begin() as db:
        stale = await db.scalars(
            select(LearningSession)
            .where(
                LearningSession.ended_at.is_(None),
                or_(
                    and_(LearningSession.state == State.PAUSED, LearningSession.resume_expires_at < now()),
                    and_(
                        LearningSession.state != State.PAUSED,
                        LearningSession.started_at < now() - OPEN_IDLE,
                        or_(LearningSession.last_turn_at.is_(None), LearningSession.last_turn_at < now() - OPEN_IDLE),
                    ),
                ),
            )
            .with_for_update(skip_locked=True)
        )
        for s in stale:
            done = s.state == State.SUMMARY
            s.state = State.SUMMARY if done else State.ABORTED
            s.phase_step, s.ended_at = Step.NONE, now()
            s.end_reason = "completed" if done else "idle_timeout"
    async with app.sessionmaker() as db:
        missing = await db.scalars(
            select(LearningSession.id)
            .outerjoin(Report, Report.session_id == LearningSession.id)
            .where(
                LearningSession.ended_at.is_not(None),
                HAS_REPORT,
                or_(Report.id.is_(None), Report.status.in_(["queued", "processing"])),
            )
            .limit(200)
        )
        ids = list(missing)
    for session_id in ids:
        await create_report(app, session_id)


async def sweep_forever(app: Container) -> None:
    while True:
        try:
            await sweep(app)
        except Exception:
            log.exception("sweep_failed")
        await asyncio.sleep(SWEEP_EVERY_S)
